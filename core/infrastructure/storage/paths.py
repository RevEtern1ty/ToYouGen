from pathlib import Path

from exceptions.validation import ValidationError

BASE_DIR = Path(__file__).resolve().parents[3]

DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
TOPICS_FILE = BASE_DIR / "topics.yaml"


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


def is_link_like(path: Path) -> bool:
    junction_check = getattr(path, "is_junction", None)
    if path.is_symlink() or bool(junction_check and junction_check()):
        return True
    try:
        attributes = int(getattr(path.lstat(), "st_file_attributes", 0))
    except OSError:
        return False
    return bool(attributes & 0x400)
