from __future__ import annotations

import json
from pathlib import Path

from exceptions.validation import ValidationError


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: dict) -> Path:
    ensure_parent(path)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def read_json(path: Path) -> dict:
    if not path.exists():
        raise ValidationError(f"JSON artifact not found: {path}")
    if not path.is_file():
        raise ValidationError(f"JSON artifact path is not a file: {path}")

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON artifact {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValidationError(f"JSON artifact must contain an object: {path}")
    return data


def write_text(path: Path, text: str) -> Path:
    ensure_parent(path)
    path.write_text(text, encoding="utf-8")
    return path
