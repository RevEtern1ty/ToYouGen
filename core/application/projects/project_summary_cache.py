"""Cache project summaries and refresh them when their inputs change."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.atomic import atomic_write_json


PROJECT_SUMMARY_CACHE_SCHEMA_VERSION = 1
PROJECT_SUMMARY_CONTRACT_VERSION = 1
_SUMMARY_FIELDS = frozenset(
    {
        "current_stage",
        "draft_count",
        "stale_count",
        "validation_state",
        "health",
    }
)


@dataclass(frozen=True)
class TreeSnapshot:
    fingerprint: str
    latest_modified_ns: int | None
    entry_count: int

    @property
    def latest_modified(self) -> str | None:
        if self.latest_modified_ns is None:
            return None
        return (
            datetime.fromtimestamp(
                self.latest_modified_ns / 1_000_000_000,
                timezone.utc,
            )
            .isoformat()
            .replace("+00:00", "Z")
        )


class ProjectSummaryCache:
    """Best-effort derived cache keyed by a metadata-only tree fingerprint."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def load(
        self,
        topic_id: str,
        *,
        project_created_at: str | None,
        tree_fingerprint: str,
    ) -> dict[str, Any] | None:
        path = self.path(topic_id)
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, UnicodeError, json.JSONDecodeError):
            return None
        if not isinstance(value, dict):
            return None
        if (
            value.get("schema_version") != PROJECT_SUMMARY_CACHE_SCHEMA_VERSION
            or value.get("contract_version") != PROJECT_SUMMARY_CONTRACT_VERSION
            or value.get("topic_id") != topic_id
            or value.get("project_created_at") != project_created_at
            or value.get("tree_fingerprint") != tree_fingerprint
        ):
            return None
        summary = value.get("summary")
        if not _valid_summary(summary):
            return None
        return {field: summary[field] for field in sorted(_SUMMARY_FIELDS)}

    def save(
        self,
        topic_id: str,
        *,
        project_created_at: str | None,
        tree_fingerprint: str,
        summary: Mapping[str, Any],
    ) -> bool:
        if not _valid_summary(summary):
            raise ValueError("project summary cache payload is invalid")
        try:
            atomic_write_json(
                self.path(topic_id),
                {
                    "schema_version": PROJECT_SUMMARY_CACHE_SCHEMA_VERSION,
                    "contract_version": PROJECT_SUMMARY_CONTRACT_VERSION,
                    "topic_id": topic_id,
                    "project_created_at": project_created_at,
                    "tree_fingerprint": tree_fingerprint,
                    "summary": {
                        field: summary[field]
                        for field in sorted(_SUMMARY_FIELDS)
                    },
                },
            )
        except OSError:
            return False
        return True

    def path(self, topic_id: str) -> Path:
        topic_id = validate_topic_id(topic_id)
        return self.root / f"{topic_id}.json"


def scan_tree(root: Path) -> TreeSnapshot:
    """Fingerprint names and metadata without reading artifact contents."""

    root = Path(root)
    digest = hashlib.sha256()
    latest: int | None = None
    entry_count = 0
    try:
        root_stat = root.lstat()
    except FileNotFoundError:
        digest.update(b"MISSING")
        return TreeSnapshot(digest.hexdigest(), None, 0)

    latest = root_stat.st_mtime_ns
    digest.update(_entry_payload(".", root_stat, "root"))
    entry_count += 1
    if not stat.S_ISDIR(root_stat.st_mode) or _is_link_like(root):
        return TreeSnapshot(digest.hexdigest(), latest, entry_count)

    pending: list[tuple[Path, str]] = [(root, "")]
    while pending:
        directory, prefix = pending.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise OSError(
                f"cannot scan project state directory: {directory}"
            ) from exc
        child_directories: list[tuple[Path, str]] = []
        for entry in entries:
            relative = f"{prefix}/{entry.name}" if prefix else entry.name
            try:
                metadata = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise OSError(
                    f"cannot inspect project state path: {entry.path}"
                ) from exc
            kind = (
                "dir"
                if stat.S_ISDIR(metadata.st_mode)
                else "file"
                if stat.S_ISREG(metadata.st_mode)
                else "other"
            )
            digest.update(_entry_payload(relative, metadata, kind))
            latest = max(latest, metadata.st_mtime_ns)
            entry_count += 1
            if kind == "dir" and not entry.is_symlink():
                candidate = Path(entry.path)
                if not _is_link_like(candidate):
                    child_directories.append((candidate, relative))
        pending.extend(reversed(child_directories))
    return TreeSnapshot(digest.hexdigest(), latest, entry_count)


def latest_modified(*snapshots: TreeSnapshot) -> str | None:
    values = [
        item.latest_modified_ns
        for item in snapshots
        if item.latest_modified_ns is not None
    ]
    if not values:
        return None
    return TreeSnapshot("", max(values), 0).latest_modified


def _entry_payload(relative: str, value: os.stat_result, kind: str) -> bytes:
    size = 0 if kind in {"root", "dir"} else value.st_size
    modified = 0 if kind in {"root", "dir"} else value.st_mtime_ns
    return (
        f"{relative}\0{kind}\0{size}\0{modified}\0"
        f"{value.st_mode}\n"
    ).encode("utf-8", errors="surrogatepass")


def _is_link_like(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    return bool(is_junction and is_junction())


def _valid_summary(value: Any) -> bool:
    if not isinstance(value, Mapping) or set(value) != _SUMMARY_FIELDS:
        return False
    if not isinstance(value.get("current_stage"), str):
        return False
    for field in ("draft_count", "stale_count"):
        item = value.get(field)
        if isinstance(item, bool) or not isinstance(item, int) or item < 0:
            return False
    return (
        value.get("validation_state")
        in {"NOT_GENERATED", "VALID", "INVALID", "STALE"}
        and value.get("health") in {"HEALTHY", "DRAFTS", "STALE"}
    )
