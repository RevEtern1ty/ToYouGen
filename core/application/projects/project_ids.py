"""Derive and validate stable project identifiers."""

from __future__ import annotations

import json
import re
import secrets
import threading
from pathlib import Path

from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.topic_registry import load_registry
from exceptions.validation import ValidationError


PROJECT_ID_PATTERN = re.compile(r"^prj_[0-9a-f]{8}$")
PROJECT_ID_PREFIX = "prj_"
PROJECT_ID_RANDOM_BYTES = 4
PROJECT_ID_ALLOCATION_ATTEMPTS = 128
_ALLOCATION_LOCK = threading.RLock()


class ProjectIdAllocator:
    """Allocate short opaque project IDs and remember every issued value."""

    def __init__(self, *, data_dir: Path, topics_file: Path) -> None:
        self.data_dir = Path(data_dir)
        self.topics_file = Path(topics_file)
        self.ledger_path = self.data_dir / ".toyougen" / "project_ids.json"

    def allocate(self) -> str:
        with _ALLOCATION_LOCK:
            allocated = self._allocated_ids()
            unavailable = allocated | set(load_registry(self.topics_file))
            for _attempt in range(PROJECT_ID_ALLOCATION_ATTEMPTS):
                candidate = PROJECT_ID_PREFIX + secrets.token_hex(
                    PROJECT_ID_RANDOM_BYTES
                )
                if candidate in unavailable or (self.data_dir / candidate).exists():
                    continue
                self._write(allocated | {candidate})
                return candidate
        raise ValidationError("could not allocate a unique project identifier")

    def reserve(self, project_id: str) -> None:
        """Remember an explicitly supplied legacy-compatible project ID."""

        with _ALLOCATION_LOCK:
            allocated = self._allocated_ids()
            if project_id not in allocated:
                self._write(allocated | {project_id})

    def _allocated_ids(self) -> set[str]:
        try:
            raw = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return set()
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid project ID ledger: {exc}") from exc
        if not isinstance(raw, dict) or raw.get("schema_version") != 1:
            raise ValidationError("invalid project ID ledger schema")
        values = raw.get("allocated_ids")
        if not isinstance(values, list) or not all(
            isinstance(value, str) and value for value in values
        ):
            raise ValidationError("invalid allocated project ID list")
        return set(values)

    def _write(self, allocated: set[str]) -> None:
        atomic_write_json(
            self.ledger_path,
            {
                "schema_version": 1,
                "allocated_ids": sorted(allocated),
            },
        )
