"""Publish files and directories through staged filesystem replacements."""

import json
import os
import shutil
from pathlib import Path
from typing import Callable, Mapping
from uuid import uuid4

from core.infrastructure.storage.path_policy import (
    make_parents,
    native_path,
    path_exists,
    path_is_file,
    replace_path,
    unlink_path,
)


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8") -> Path:
    """Replace a text file atomically using a temporary sibling."""
    make_parents(path.parent)
    temp_path = _temporary_sibling(path, "tmp")
    try:
        with open(native_path(temp_path), "w", encoding=encoding) as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        replace_path(temp_path, path)
    finally:
        if path_exists(temp_path):
            unlink_path(temp_path, missing_ok=True)
    return path


def atomic_write_json(path: Path, data: object, *, indent: int | None = 2) -> Path:
    payload = json.dumps(data, indent=indent, ensure_ascii=False)
    return atomic_write_text(path, payload)


def atomic_write_bytes(path: Path, data: bytes) -> Path:
    return atomic_publish_file(path, lambda temp_path: temp_path.write_bytes(data))


def atomic_publish_file(path: Path, writer: Callable[[Path], object]) -> Path:
    """Publish a file only after a writer completes successfully."""
    make_parents(path.parent)
    temp_path = _temporary_sibling(path, "tmp")
    try:
        writer(Path(native_path(temp_path)))
        replace_path(temp_path, path)
    finally:
        if path_exists(temp_path):
            unlink_path(temp_path, missing_ok=True)
    return path


def atomic_publish_files(
    writers: Mapping[Path, Callable[[Path], object]],
) -> tuple[Path, ...]:
    """Publish related files together, restoring previous files on failure."""
    items = [(Path(path), writer) for path, writer in writers.items()]
    if not items:
        raise ValueError("writers must contain at least one file")

    temp_paths: dict[Path, Path] = {}
    backup_paths: dict[Path, Path] = {}
    published: list[Path] = []
    succeeded = False

    try:
        for path, writer in items:
            make_parents(path.parent)
            temp_path = _temporary_sibling(path, "tmp")
            temp_paths[path] = temp_path
            writer(Path(native_path(temp_path)))
            if not path_is_file(temp_path):
                raise FileNotFoundError(
                    f"Artifact writer did not create a file: {temp_path}"
                )

        for path, _ in items:
            if not path_exists(path):
                continue
            if not path_is_file(path):
                raise IsADirectoryError(f"Artifact target is not a file: {path}")
            backup_path = _temporary_sibling(path, "backup")
            replace_path(path, backup_path)
            backup_paths[path] = backup_path

        for path, _ in items:
            replace_path(temp_paths[path], path)
            published.append(path)
        succeeded = True
    except Exception:
        for path in reversed(published):
            if path_is_file(path):
                unlink_path(path, missing_ok=True)
        for path, _ in reversed(items):
            backup_path = backup_paths.get(path)
            if backup_path and path_exists(backup_path):
                replace_path(backup_path, path)
        raise
    finally:
        for temp_path in temp_paths.values():
            if path_exists(temp_path):
                unlink_path(temp_path, missing_ok=True)
        if succeeded:
            for backup_path in backup_paths.values():
                if path_exists(backup_path):
                    unlink_path(backup_path, missing_ok=True)

    return tuple(path for path, _ in items)


def _temporary_sibling(path: Path, purpose: str) -> Path:
    marker = "t" if purpose == "tmp" else "b"
    suffix = ".tmp" if purpose == "tmp" else ""
    return path.parent / f".{marker}-{uuid4().hex[:10]}{suffix}"


def atomic_publish_directory(
    path: Path,
    builder: Callable[[Path], object],
    *,
    replace_existing: bool = True,
) -> Path:
    """Build a directory off-path and swap it into place with rollback."""
    make_parents(path.parent)
    staging_path = path.parent / f".publish-{uuid4().hex[:8]}"
    os.mkdir(native_path(staging_path))
    backup_path: Path | None = None
    try:
        builder(Path(native_path(staging_path)))
        if path_exists(path):
            if not replace_existing:
                raise FileExistsError(
                    f"Artifact directory already exists: {path}"
                )
            if not os.path.isdir(native_path(path)):
                raise NotADirectoryError(f"Artifact target is not a directory: {path}")
            backup_path = path.parent / f".b-{uuid4().hex[:10]}"
            replace_path(path, backup_path)
        replace_path(staging_path, path)
    except Exception:
        if backup_path and path_exists(backup_path):
            if path_exists(path):
                shutil.rmtree(native_path(path))
            replace_path(backup_path, path)
        raise
    finally:
        if path_exists(staging_path):
            shutil.rmtree(native_path(staging_path))

    if backup_path and path_exists(backup_path):
        shutil.rmtree(native_path(backup_path))
    return path
