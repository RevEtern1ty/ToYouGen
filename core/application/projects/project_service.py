from __future__ import annotations

import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.application.topic.topic_initializer import init_topic
from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.generation_job import TERMINAL_JOB_STATUSES
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.generation_job_store import GenerationJobStore
from core.infrastructure.storage.paths import (
    BASE_DIR,
    DATA_DIR,
    OUTPUT_DIR,
    TOPICS_FILE,
    ensure_within_root,
)
from core.infrastructure.storage.topic_registry import (
    TopicEntry,
    load_registry,
    remove_topic,
)
from exceptions.validation import ValidationError


MISSING_CONTENT_SHA256 = "0" * 64


class ProjectService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        exports_dir: Path | None = None,
        topics_file: Path | None = None,
        workspace_service: TopicWorkspaceService | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.exports_dir = (
            Path(exports_dir) if exports_dir is not None else BASE_DIR / "exports"
        )
        self.topics_file = (
            Path(topics_file) if topics_file is not None else TOPICS_FILE
        )
        self.workspace = workspace_service
        self.job_store = GenerationJobStore(self.output_dir)

    def list_projects(self) -> list[dict[str, Any]]:
        registry = load_registry(self.topics_file)
        return [
            self._project_summary(topic_id, TopicEntry(**entry))
            for topic_id, entry in sorted(
                registry.items(),
                key=lambda item: (
                    item[1].get("created_at") or "",
                    item[0],
                ),
                reverse=True,
            )
        ]

    def create_project(
        self,
        *,
        topic_id: str,
        title: str,
        context: str | None = None,
        niche: str | None = None,
        language: str | None = None,
        style: str | None = None,
        target_duration_sec: int | None = None,
    ) -> dict[str, Any]:
        title = _required_text(title, "title")
        topic_dir = init_topic(
            topic_id,
            title=title,
            status="draft",
            niche=_optional_text(niche),
            language=(
                _required_text(language, "language")
                if language is not None
                else None
            ),
            style=(
                _required_text(style, "style")
                if style is not None
                else None
            ),
            target_duration_sec=_optional_positive_int(
                target_duration_sec,
                "target_duration_sec",
            ),
            data_dir=self.data_dir,
            topics_file=self.topics_file,
        )
        if context is not None:
            context = _required_text(context, "context")
            atomic_write_text(topic_dir / "context.txt", context.rstrip() + "\n")
        topic_id = topic_dir.name
        entry = TopicEntry(**load_registry(self.topics_file)[topic_id])
        return self._project_summary(topic_id, entry)

    def get_context(self, topic_id: str) -> dict[str, Any]:
        path = self._topic_path(topic_id) / "context.txt"
        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise ValidationError("project context is missing") from exc
        except (OSError, UnicodeError) as exc:
            raise ValidationError(f"cannot read project context: {exc}") from exc
        return {
            "topic_id": topic_id,
            "content": content,
            "content_sha256": _sha256_text(content),
            "char_count": len(content),
            "word_count": len(content.split()),
            "line_count": len(content.splitlines()),
            "modified_at": _modified_at(path),
        }

    def save_context(
        self,
        topic_id: str,
        *,
        content: str,
        expected_content_sha256: str,
    ) -> dict[str, Any]:
        content = _required_text(content, "content").rstrip() + "\n"
        current = self.get_context(topic_id)
        if current["content_sha256"] != expected_content_sha256:
            raise ArtifactConflictError(
                "project context changed since it was loaded"
            )
        atomic_write_text(self._topic_path(topic_id) / "context.txt", content)
        return self.get_context(topic_id)

    def provider_settings(self, topic_id: str) -> dict[str, Any]:
        config = load_generation_config(self._topic_path(topic_id))
        generation = config.script.generation
        return {
            "topic_id": topic_id,
            "language": config.script.language,
            "style": config.script.style,
            "tone": config.script.tone,
            "target_duration_sec": config.script.target_duration_sec,
            "provider": generation.provider,
            "model": generation.model,
            "timeout_sec": generation.timeout_sec,
            "temperature": generation.temperature,
            "scene_mode": config.script.scene_mode,
            "fixed_scene_count": config.script.fixed_scene_count,
            "max_scenes": config.script.max_scenes,
            "mock_available": True,
            "secrets_exposed": False,
        }

    def effective_config(self, topic_id: str) -> dict[str, Any]:
        config = load_generation_config(self._topic_path(topic_id))
        return {
            "script": {
                "scene_mode": config.script.scene_mode,
                "fixed_scene_count": config.script.fixed_scene_count,
                "max_scenes": config.script.max_scenes,
                "language": config.script.language,
                "style": config.script.style,
                "tone": config.script.tone,
                "target_duration_sec": config.script.target_duration_sec,
                "generation": {
                    "provider": config.script.generation.provider,
                    "model": config.script.generation.model,
                    "timeout_sec": config.script.generation.timeout_sec,
                    "temperature": config.script.generation.temperature,
                },
            },
            "tts": {
                "enabled": config.tts.enabled,
                "voice": config.tts.voice,
                "speed": config.tts.speed,
            },
            "images": {
                "enabled": config.images.enabled,
                "images_per_scene": config.images.images_per_scene,
                "width": config.images.width,
                "height": config.images.height,
            },
            "video": {
                "enabled": config.video.enabled,
                "fps": config.video.fps,
                "format": config.video.format,
                "max_duration_sec": config.video.max_duration_sec,
            },
        }

    def delete_project(
        self,
        topic_id: str,
        *,
        confirmation: str,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        if confirmation != topic_id:
            raise ValidationError(
                "confirmation must exactly match the topic ID"
            )
        active_jobs = [
            job
            for job in self.job_store.list_jobs()
            if job.topic_id == topic_id
            and job.status not in TERMINAL_JOB_STATUSES
        ]
        if active_jobs:
            raise ValidationError(
                "project cannot be deleted while a job is active"
            )
        deleted: list[str] = []
        for root in (self.data_dir, self.output_dir, self.exports_dir):
            path = ensure_within_root(root / topic_id, root)
            if path.exists():
                if not path.is_dir() or path.is_symlink():
                    raise ValidationError(
                        f"project path is not a safe directory: {path}"
                    )
                shutil.rmtree(path)
                deleted.append(root.name)
        registry_removed = remove_topic(topic_id, self.topics_file)
        return {
            "topic_id": topic_id,
            "deleted_roots": deleted,
            "registry_removed": registry_removed,
        }

    def topic_document(self, topic_id: str) -> dict[str, Any]:
        path = self._topic_path(topic_id) / "topic.yaml"
        try:
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"invalid topic metadata: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("topic metadata must be an object")
        return dict(value)

    def _project_summary(
        self,
        topic_id: str,
        entry: TopicEntry,
    ) -> dict[str, Any]:
        data_root = resolve_topic_path(self.data_dir, topic_id)
        output_root = resolve_topic_path(self.output_dir, topic_id)
        summary: dict[str, Any] = {
            "topic_id": topic_id,
            "title": entry.title,
            "status": entry.status,
            "created_at": entry.created_at,
            "last_modified": _latest_modified(data_root, output_root),
            "current_stage": "context",
            "draft_count": 0,
            "stale_count": 0,
            "validation_state": "NOT_GENERATED",
            "last_job": self._last_job(topic_id),
            "error": None,
        }
        if not data_root.is_dir():
            summary["error"] = "Project data directory is missing."
            return summary
        if self.workspace is None:
            return summary
        try:
            workspace = self.workspace.get_workspace(topic_id).to_dict()
        except (OSError, UnicodeError, ValidationError) as exc:
            summary["error"] = str(exc)
            return summary
        artifacts = workspace["artifact_summaries"]
        summary["draft_count"] = sum(
            1 for artifact in artifacts if artifact["draft_exists"]
        )
        summary["stale_count"] = sum(
            1
            for artifact in artifacts
            if artifact["draft_stale"] or artifact["approval_stale"]
        )
        validation = workspace["validation_summary"]
        if validation["available"]:
            summary["validation_state"] = (
                "STALE"
                if validation["stale"]
                else ("VALID" if validation["valid"] else "INVALID")
            )
        summary["current_stage"] = _current_stage(workspace)
        return summary

    def _last_job(self, topic_id: str) -> dict[str, Any] | None:
        jobs = [
            job
            for job in self.job_store.list_jobs()
            if job.topic_id == topic_id
        ]
        if not jobs:
            return None
        return jobs[0].to_dict()

    def _topic_path(self, topic_id: str) -> Path:
        topic_id = validate_topic_id(topic_id)
        if topic_id not in load_registry(self.topics_file):
            raise ValidationError(f"Unknown topic: {topic_id}")
        path = resolve_topic_path(self.data_dir, topic_id)
        if not path.is_dir():
            raise ValidationError(f"Topic folder not found: {path}")
        return path


def _current_stage(workspace: dict[str, Any]) -> str:
    final_summary = workspace["final_script"]["summary"]
    if final_summary["approved_revision_id"]:
        return "quality"
    if final_summary["available"]:
        return "final_script"
    scripts = workspace["scene_scripts"]
    if scripts and all(
        script["summary"]["approved_revision_id"] for script in scripts
    ):
        return "final_script"
    if any(script["summary"]["available"] for script in scripts):
        return "scene_scripts"
    if workspace["scenes"]["scenes"]:
        return "scenes"
    if workspace["outline"]["summary"]["available"]:
        return "outline"
    return "context"


def _latest_modified(*roots: Path) -> str | None:
    timestamps: list[float] = []
    for root in roots:
        if not root.exists():
            continue
        timestamps.append(root.stat().st_mtime)
        for path in root.rglob("*"):
            try:
                timestamps.append(path.stat().st_mtime)
            except OSError:
                continue
    if not timestamps:
        return None
    return (
        datetime.fromtimestamp(max(timestamps), timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _modified_at(path: Path) -> str:
    return (
        datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError("optional text values must be strings")
    return value.strip() or None


def _optional_positive_int(value: Any, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f"{field} must be a positive integer")
    return value
