"""Inspect the installed release and coordinate runtime upgrades."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.application.operator.settings_service import OperatorSettingsService
from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.infrastructure.storage.paths import is_link_like
from core.version import (
    APP_DATA_SCHEMA_VERSION,
    APP_VERSION,
    MIN_SUPPORTED_DATA_SCHEMA_VERSION,
    release_metadata,
)
from exceptions.validation import ValidationError


class ReleaseService:
    def __init__(
        self,
        settings: OperatorSettingsService | None = None,
        *,
        schema_path: Path | None = None,
    ) -> None:
        self.settings = settings or OperatorSettingsService()
        state_directory = self.settings.base_dir / (
            "runtime" if self.settings.managed_runtime else "output/.toyougen"
        )
        self.schema_path = (
            Path(schema_path)
            if schema_path is not None
            else state_directory / "schema.json"
        )

    def inspect(self) -> dict[str, Any]:
        marker = self._read_marker()
        marker_version = marker.get("schema_version") if marker else None
        versions = self._project_schema_versions()
        detected = [value for value in versions.values() if value is not None]
        if marker_version is not None:
            detected.append(marker_version)
        newest = max(detected, default=APP_DATA_SCHEMA_VERSION)
        oldest = min(detected, default=APP_DATA_SCHEMA_VERSION)
        self._require_supported(oldest, newest)
        migration_required = (
            marker_version != APP_DATA_SCHEMA_VERSION
            or any(value is None for value in versions.values())
        )
        return {
            **release_metadata(),
            "status": "MIGRATION_REQUIRED" if migration_required else "COMPATIBLE",
            "schema_path": str(self.schema_path),
            "runtime_schema_version": marker_version,
            "project_count": len(versions),
            "legacy_project_count": sum(
                value is None for value in versions.values()
            ),
        }

    def ensure_compatible(self) -> dict[str, Any]:
        return self.inspect()

    def migrate(self) -> dict[str, Any]:
        before = self.inspect()
        values = self.settings.get_settings()["settings"]
        for field in ("data_dir", "output_dir", "export_dir", "backup_dir"):
            self.settings.resolve_runtime_path(values[field], field).mkdir(
                parents=True,
                exist_ok=True,
            )
        self.settings.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings.secrets_path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path.parent.mkdir(parents=True, exist_ok=True)

        changed_projects: list[str] = []
        for topic_id, path, version in self._project_documents():
            if version is not None:
                continue
            document = self._load_topic_document(path)
            document["schema_version"] = APP_DATA_SCHEMA_VERSION
            atomic_write_text(
                path,
                yaml.safe_dump(document, sort_keys=False, allow_unicode=True),
            )
            changed_projects.append(topic_id)

        marker = {
            "schema_version": APP_DATA_SCHEMA_VERSION,
            "application_version": APP_VERSION,
            "migrated_at": _utc_now(),
        }
        atomic_write_json(self.schema_path, marker)
        return {
            "status": "MIGRATED",
            "before": before,
            "after": self.inspect(),
            "changed_projects": changed_projects,
        }

    def _read_marker(self) -> dict[str, Any]:
        if not self.schema_path.is_file():
            return {}
        try:
            value = json.loads(self.schema_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid runtime schema marker: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("invalid runtime schema marker: expected object")
        version = value.get("schema_version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValidationError(
                "invalid runtime schema marker: schema_version must be an integer"
            )
        return dict(value)

    def _project_schema_versions(self) -> dict[str, int | None]:
        return {
            topic_id: version
            for topic_id, _path, version in self._project_documents()
        }

    def _project_documents(self) -> list[tuple[str, Path, int | None]]:
        values = self.settings.get_settings()["settings"]
        data_root = self.settings.resolve_runtime_path(
            values["data_dir"], "data_dir"
        )
        if not data_root.is_dir():
            return []
        documents: list[tuple[str, Path, int | None]] = []
        for topic_root in sorted(data_root.iterdir()):
            if not topic_root.is_dir() or topic_root.name.startswith("."):
                continue
            if is_link_like(topic_root):
                raise ValidationError(
                    f"release compatibility refuses linked project: {topic_root}"
                )
            path = topic_root / "topic.yaml"
            if not path.is_file():
                continue
            document = self._load_topic_document(path)
            version = document.get("schema_version")
            if version is not None and (
                isinstance(version, bool) or not isinstance(version, int)
            ):
                raise ValidationError(
                    f"invalid project schema_version: {topic_root.name}"
                )
            documents.append((topic_root.name, path, version))
        return documents

    @staticmethod
    def _load_topic_document(path: Path) -> dict[str, Any]:
        try:
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"invalid project metadata: {path}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError(f"invalid project metadata: {path}: expected object")
        return dict(value)

    @staticmethod
    def _require_supported(oldest: int, newest: int) -> None:
        if newest > APP_DATA_SCHEMA_VERSION:
            raise ValidationError(
                "application data was created by a newer ToYouGen release "
                f"(schema {newest}); this release supports up to "
                f"{APP_DATA_SCHEMA_VERSION}"
            )
        if oldest < MIN_SUPPORTED_DATA_SCHEMA_VERSION:
            raise ValidationError(
                f"application data schema {oldest} is too old; minimum "
                f"supported schema is {MIN_SUPPORTED_DATA_SCHEMA_VERSION}"
            )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
