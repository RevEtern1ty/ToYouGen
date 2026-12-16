"""Verify the release archive checksum, manifest, paths, and member hashes."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
from typing import BinaryIO, Sequence
import zipfile


CHUNK_BYTES = 1024 * 1024
MAX_MEMBER_BYTES = 512 * 1024 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
EXPECTED_DELIVERY = {
    "internet_required_for_install": True,
    "package_index_required": True,
    "python_embedded": False,
    "wheelhouse_embedded": False,
    "ffmpeg_embedded": False,
    "offline_bundle": False,
}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--checksum", type=Path, required=True)
    parser.add_argument("--json-output", type=Path)
    return parser.parse_args(argv)


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return stream_sha256(stream)


def stream_sha256(stream: BinaryIO) -> str:
    digest = hashlib.sha256()
    while chunk := stream.read(CHUNK_BYTES):
        digest.update(chunk)
    return digest.hexdigest()


def expected_archive_hash(checksum_path: Path, archive_name: str) -> str:
    fields = checksum_path.read_text(encoding="ascii").strip().split()
    if len(fields) != 2 or fields[1] != archive_name:
        raise ValueError("archive checksum must contain the exact archive filename")
    digest = fields[0].lower()
    if len(digest) != 64 or any(value not in "0123456789abcdef" for value in digest):
        raise ValueError("archive checksum does not contain a valid SHA-256")
    return digest


def _safe_relative_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (
        not name
        or "\\" in name
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
        or ":" in path.parts[0]
    ):
        raise ValueError(f"unsafe release member path: {name!r}")
    return path


def _validate_info(info: zipfile.ZipInfo) -> None:
    _safe_relative_member(info.filename)
    mode = info.external_attr >> 16
    if stat.S_ISLNK(mode):
        raise ValueError(f"release archive contains a symlink: {info.filename}")
    if info.flag_bits & 0x1:
        raise ValueError(f"release archive contains encrypted data: {info.filename}")
    if info.file_size > MAX_MEMBER_BYTES:
        raise ValueError(f"release member exceeds size limit: {info.filename}")
    compressed = max(info.compress_size, 1)
    if info.file_size / compressed > MAX_COMPRESSION_RATIO:
        raise ValueError(f"release member exceeds compression-ratio limit: {info.filename}")


def verify_release_archive(archive_path: Path, checksum_path: Path) -> dict[str, object]:
    archive_path = archive_path.resolve()
    checksum_path = checksum_path.resolve()
    expected_hash = expected_archive_hash(checksum_path, archive_path.name)
    actual_hash = file_sha256(archive_path)
    if actual_hash != expected_hash:
        raise ValueError("release archive SHA-256 does not match its checksum file")

    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise ValueError("release archive contains duplicate member names")
        for info in infos:
            _validate_info(info)
        total_bytes = sum(info.file_size for info in infos)
        if total_bytes > MAX_TOTAL_BYTES:
            raise ValueError("release archive exceeds total expanded-size limit")
        roots = {_safe_relative_member(name).parts[0] for name in names}
        if len(roots) != 1:
            raise ValueError("release archive must contain one top-level directory")
        root = next(iter(roots))
        manifest_name = f"{root}/release-manifest.json"
        if manifest_name not in names:
            raise ValueError("release-manifest.json is missing")
        manifest = json.loads(archive.read(manifest_name).decode("utf-8"))
        if manifest.get("release_model") != "windows-source-bootstrap":
            raise ValueError("release manifest has the wrong delivery model")
        if manifest.get("delivery") != EXPECTED_DELIVERY:
            raise ValueError("release manifest delivery contract is inconsistent")
        source_revision = str(manifest.get("source_revision", ""))
        if len(source_revision) != 40 or any(
            value not in "0123456789abcdef" for value in source_revision.lower()
        ):
            raise ValueError("release manifest source revision is invalid")
        records = manifest.get("files")
        if not isinstance(records, list):
            raise ValueError("release manifest files must be a list")
        expected_members: set[str] = set()
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("release manifest file record must be an object")
            relative = _safe_relative_member(str(record.get("path", "")))
            member_name = f"{root}/{relative.as_posix()}"
            if member_name in expected_members:
                raise ValueError(f"duplicate manifest record: {relative}")
            expected_members.add(member_name)
            if member_name not in names:
                raise ValueError(f"manifest member is missing: {relative}")
            info = archive.getinfo(member_name)
            if info.file_size != record.get("size_bytes"):
                raise ValueError(f"manifest size mismatch: {relative}")
            with archive.open(info) as stream:
                digest = stream_sha256(stream)
            if digest != record.get("sha256"):
                raise ValueError(f"manifest SHA-256 mismatch: {relative}")
        actual_members = set(names) - {manifest_name}
        if actual_members != expected_members:
            extras = sorted(actual_members - expected_members)
            raise ValueError(f"unmanifested release member(s): {extras}")

    return {
        "status": "verified",
        "archive": archive_path.name,
        "archive_sha256": actual_hash,
        "archive_size_bytes": archive_path.stat().st_size,
        "expanded_size_bytes": total_bytes,
        "file_count": len(records),
        "source_revision": source_revision,
        "intended_tag": manifest.get("intended_tag"),
        "release_model": manifest.get("release_model"),
        "manifest_verification": "passed",
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    result = verify_release_archive(args.archive, args.checksum)
    payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
