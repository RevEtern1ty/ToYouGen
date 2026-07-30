import json
import shutil
import tempfile
from pathlib import Path
from typing import Callable, Mapping
from uuid import uuid4


def atomic_write_text(path: Path, text: str, *, encoding: str = "utf-8") -> Path:
    """Replace a text file atomically using a temporary sibling."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = _temporary_sibling(path, "tmp")
    try:
        temp_path.write_text(text, encoding=encoding)
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    return path


def atomic_write_json(path: Path, data: object, *, indent: int = 2) -> Path:
    payload = json.dumps(data, indent=indent, ensure_ascii=False)
    return atomic_write_text(path, payload)


def atomic_write_bytes(path: Path, data: bytes) -> Path:
    return atomic_publish_file(path, lambda temp_path: temp_path.write_bytes(data))


def atomic_publish_file(path: Path, writer: Callable[[Path], object]) -> Path:
    """Publish a file only after a writer completes successfully."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = _temporary_sibling(path, "tmp")
    try:
        writer(temp_path)
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()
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
            path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = _temporary_sibling(path, "tmp")
            temp_paths[path] = temp_path
            writer(temp_path)
            if not temp_path.is_file():
                raise FileNotFoundError(
                    f"Artifact writer did not create a file: {temp_path}"
                )

        for path, _ in items:
            if not path.exists():
                continue
            if not path.is_file():
                raise IsADirectoryError(f"Artifact target is not a file: {path}")
            backup_path = _temporary_sibling(path, "backup")
            path.replace(backup_path)
            backup_paths[path] = backup_path

        for path, _ in items:
            temp_paths[path].replace(path)
            published.append(path)
        succeeded = True
    except Exception:
        for path in reversed(published):
            if path.exists() and path.is_file():
                path.unlink()
        for path, _ in reversed(items):
            backup_path = backup_paths.get(path)
            if backup_path and backup_path.exists():
                backup_path.replace(path)
        raise
    finally:
        for temp_path in temp_paths.values():
            if temp_path.exists():
                temp_path.unlink()
        if succeeded:
            for backup_path in backup_paths.values():
                if backup_path.exists():
                    backup_path.unlink()

    return tuple(path for path, _ in items)


def _temporary_sibling(path: Path, purpose: str) -> Path:
    suffix = ".tmp" if purpose == "tmp" else ""
    return path.parent / f".{purpose}-{uuid4().hex}{suffix}"


def atomic_publish_directory(
    path: Path,
    builder: Callable[[Path], object],
    *,
    replace_existing: bool = True,
) -> Path:
    """Build a directory off-path and swap it into place with rollback."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = Path(
        tempfile.mkdtemp(prefix=f".{path.name}.publish-", dir=path.parent)
    )
    backup_path: Path | None = None
    try:
        builder(staging_path)
        if path.exists():
            if not replace_existing:
                raise FileExistsError(
                    f"Artifact directory already exists: {path}"
                )
            if not path.is_dir():
                raise NotADirectoryError(f"Artifact target is not a directory: {path}")
            backup_path = path.parent / f".{path.name}.backup-{uuid4().hex}"
            path.replace(backup_path)
        staging_path.replace(path)
    except Exception:
        if backup_path and backup_path.exists():
            if path.exists():
                shutil.rmtree(path)
            backup_path.replace(path)
        raise
    finally:
        if staging_path.exists():
            shutil.rmtree(staging_path)

    if backup_path and backup_path.exists():
        shutil.rmtree(backup_path)
    return path
