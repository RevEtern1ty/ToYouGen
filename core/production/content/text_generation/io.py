"""Read and publish generation documents using the runtime path policy."""

from __future__ import annotations

import json
from pathlib import Path

from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.path_policy import (
    make_parents,
    native_path,
    path_exists,
    path_is_file,
)
from exceptions.validation import ValidationError


def ensure_parent(path: Path) -> None:
    make_parents(path.parent)


def write_json(path: Path, data: dict) -> Path:
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return atomic_write_text(path, payload)


def read_json(path: Path) -> dict:
    if not path_exists(path):
        raise ValidationError(f"JSON artifact not found: {path}")
    if not path_is_file(path):
        raise ValidationError(f"JSON artifact path is not a file: {path}")

    try:
        with open(native_path(path), "r", encoding="utf-8") as stream:
            data = json.load(stream)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON artifact {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValidationError(f"JSON artifact must contain an object: {path}")
    return data


def write_text(path: Path, text: str) -> Path:
    return atomic_write_text(path, text)
