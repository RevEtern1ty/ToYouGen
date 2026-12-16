"""Resolve checkout and managed runtime roots and enforce path containment."""

import os
from pathlib import Path

from exceptions.validation import ValidationError

SOURCE_DIR = Path(__file__).resolve().parents[3]
# BASE_DIR remains the source root for backwards-compatible imports and for
# locating immutable application resources.
BASE_DIR = SOURCE_DIR


def _runtime_root() -> Path:
    configured = os.environ.get("TOYOUGEN_RUNTIME_ROOT")
    if not configured:
        return SOURCE_DIR
    candidate = Path(configured).expanduser()
    if not candidate.is_absolute():
        raise RuntimeError("TOYOUGEN_RUNTIME_ROOT must be an absolute path")
    return candidate.resolve(strict=False)


RUNTIME_ROOT = _runtime_root()
MANAGED_RUNTIME = RUNTIME_ROOT != SOURCE_DIR

DATA_DIR = RUNTIME_ROOT / ("projects" if MANAGED_RUNTIME else "data")
OUTPUT_DIR = RUNTIME_ROOT / ("outputs" if MANAGED_RUNTIME else "output")
EXPORTS_DIR = RUNTIME_ROOT / "exports"
BACKUPS_DIR = RUNTIME_ROOT / "backups"
CACHE_DIR = RUNTIME_ROOT / "cache"
LOGS_DIR = RUNTIME_ROOT / ("logs" if MANAGED_RUNTIME else "output/.toyougen/logs")
CONFIG_DIR = RUNTIME_ROOT / ("config" if MANAGED_RUNTIME else "data/.toyougen")
SECRETS_DIR = RUNTIME_ROOT / ("secrets" if MANAGED_RUNTIME else "data/.toyougen")
STATE_DIR = RUNTIME_ROOT / ("runtime" if MANAGED_RUNTIME else "output/.toyougen")
TOPICS_FILE = DATA_DIR / "topics.yaml" if MANAGED_RUNTIME else SOURCE_DIR / "topics.yaml"


def ensure_within_root(path: Path, root: Path) -> Path:
    root_resolved = root.resolve(strict=False)
    path_resolved = path.resolve(strict=False)

    try:
        path_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValidationError(
            f"Refusing path outside allowed root: {path}"
        ) from exc

    return path


def filesystem_path(path: Path) -> Path:
    """Use the Win32 extended form so nested immutable artifacts remain openable."""

    candidate = Path(path)
    if os.name != "nt":
        return candidate
    value = str(candidate.absolute())
    if value.startswith("\\\\?\\"):
        return candidate
    if value.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + value[2:])
    return Path("\\\\?\\" + value)


def is_link_like(path: Path) -> bool:
    junction_check = getattr(path, "is_junction", None)
    if path.is_symlink() or bool(junction_check and junction_check()):
        return True
    try:
        attributes = int(getattr(path.lstat(), "st_file_attributes", 0))
    except OSError:
        return False
    return bool(attributes & 0x400)
