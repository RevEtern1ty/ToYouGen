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
