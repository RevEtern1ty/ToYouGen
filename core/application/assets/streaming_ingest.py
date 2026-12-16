"""Stage bounded upload streams while hashing the incoming bytes."""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from core.infrastructure.storage.atomic import atomic_publish_file
from core.infrastructure.storage.paths import ensure_within_root
from exceptions.validation import ValidationError


INGEST_CHUNK_BYTES = 64 * 1024
INGEST_DISK_RESERVE_BYTES = 16 * 1024 * 1024


@dataclass
class StagedUpload:
    path: Path
    size_bytes: int
    content_sha256: str
    prefix: bytes
    _cleaned: bool = False

    def open(self) -> BinaryIO:
        if self._cleaned or not self.path.is_file():
            raise ValidationError("staged upload is no longer available")
        return self.path.open("rb")

    def read_bytes(self, *, max_bytes: int) -> bytes:
        if self.size_bytes > max_bytes:
            raise ValidationError(f"uploaded file exceeds {max_bytes} bytes")
        with self.open() as stream:
            payload = stream.read(max_bytes + 1)
        if len(payload) != self.size_bytes:
            raise ValidationError("staged upload size changed before processing")
        return payload

    def publish_to(self, target: Path) -> Path:
        def writer(temporary: Path) -> None:
            digest = hashlib.sha256()
            size = 0
            with self.open() as source, temporary.open("xb") as output:
                while chunk := source.read(INGEST_CHUNK_BYTES):
                    size += len(chunk)
                    digest.update(chunk)
                    output.write(chunk)
            if size != self.size_bytes or digest.hexdigest() != self.content_sha256:
                raise ValidationError("staged upload changed during publication")

        return atomic_publish_file(target, writer)

    def cleanup(self) -> None:
        if self._cleaned:
            return
        self.path.unlink(missing_ok=True)
        self._cleaned = True

    def __enter__(self) -> "StagedUpload":
        return self

    def __exit__(self, _exc_type, _exc, _traceback) -> None:
        self.cleanup()


def stage_upload(
    stream: BinaryIO,
    *,
    content_length: int,
    max_bytes: int,
    temp_root: Path,
    chunk_bytes: int = INGEST_CHUNK_BYTES,
) -> StagedUpload:
    if content_length <= 0:
        raise ValidationError("asset body must not be empty")
    if content_length > max_bytes:
        raise ValidationError(f"asset body exceeds {max_bytes} bytes")
    if chunk_bytes <= 0:
        raise ValidationError("ingest chunk size must be positive")
    root = Path(temp_root).resolve(strict=False)
    root.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(root).free
    if free < content_length + INGEST_DISK_RESERVE_BYTES:
        raise ValidationError("insufficient disk space for staged upload")
    path = ensure_within_root(
        root / f".upload-{uuid4().hex[:16]}.part",
        root,
    )
    digest = hashlib.sha256()
    prefix = bytearray()
    written = 0
    try:
        with path.open("xb") as target:
            while written < content_length:
                chunk = stream.read(min(chunk_bytes, content_length - written))
                if not chunk:
                    raise ValidationError(
                        "upload ended before Content-Length bytes were received"
                    )
                written += len(chunk)
                if written > max_bytes:
                    raise ValidationError(f"asset body exceeds {max_bytes} bytes")
                digest.update(chunk)
                if len(prefix) < 512:
                    prefix.extend(chunk[: 512 - len(prefix)])
                target.write(chunk)
            target.flush()
        return StagedUpload(
            path=path,
            size_bytes=written,
            content_sha256=digest.hexdigest(),
            prefix=bytes(prefix),
        )
    except Exception:
        path.unlink(missing_ok=True)
        raise
