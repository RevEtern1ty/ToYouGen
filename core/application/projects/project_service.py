"""Create, inspect and manage projects in the shared topic registry."""

from __future__ import annotations

import hashlib
import os
import shutil
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.application.projects.project_summary_cache import (
    ProjectSummaryCache,
    TreeSnapshot,
    latest_modified,
    scan_tree,
)
from core.application.projects.project_ids import ProjectIdAllocator
from core.domain.config.generation_config import GenerationConfig
from core.domain.config.url_validation import (
    endpoint_hostname,
    is_loopback_hostname,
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
    DATA_DIR,
    EXPORTS_DIR,
    OUTPUT_DIR,
    TOPICS_FILE,
    ensure_within_root,
    is_link_like,
)
from core.infrastructure.storage.topic_registry import (
    TopicEntry,
    load_registry,
    save_registry,
    remove_topic,
)
from exceptions.validation import ValidationError


MISSING_CONTENT_SHA256 = "0" * 64
MAX_PROJECT_PAGE_SIZE = 100
_LAST_JOB_UNSET = object()
_MISSING_TREE_SNAPSHOT = TreeSnapshot(
    hashlib.sha256(b"MISSING").hexdigest(),
    None,
    0,
)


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
            Path(exports_dir) if exports_dir is not None else EXPORTS_DIR
        )
        self.topics_file = (
            Path(topics_file) if topics_file is not None else TOPICS_FILE
        )
        self.workspace = workspace_service
        self.job_store = GenerationJobStore(self.output_dir)
        self.summary_cache = ProjectSummaryCache(
            self.output_dir / ".toyougen" / "project_summaries"
        )
        self.id_allocator = ProjectIdAllocator(
            data_dir=self.data_dir,
            topics_file=self.topics_file,
        )

    def list_projects(self) -> list[dict[str, Any]]:
        registry = load_registry(self.topics_file)
        data_entries = _directory_entry_names(self.data_dir)
        output_entries = _directory_entry_names(self.output_dir)
        last_jobs: dict[str, dict[str, Any]] = {}
        if registry:
            for job in self.job_store.list_jobs():
                last_jobs.setdefault(job.topic_id, job.to_dict())
        projects = [
            self._project_summary(
                topic_id,
                TopicEntry(**entry),
                last_job=last_jobs.get(topic_id),
                data_entries=data_entries,
                output_entries=output_entries,
            )
            for topic_id, entry in registry.items()
        ]
        return sorted(
            projects,
            key=lambda project: (
                project["last_modified"] or project["created_at"] or "",
                project["topic_id"],
            ),
            reverse=True,
        )

    def list_projects_page(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return self.paginate_projects(
            self.list_projects(),
            limit=limit,
            cursor=cursor,
        )

    @staticmethod
    def paginate_projects(
        projects: list[dict[str, Any]],
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        if limit is not None and (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= MAX_PROJECT_PAGE_SIZE
        ):
            raise ValidationError(
                f"limit must be between 1 and {MAX_PROJECT_PAGE_SIZE}"
            )
        start = 0
        if cursor is not None:
            cursor = validate_topic_id(cursor)
            positions = {
                project["topic_id"]: index
                for index, project in enumerate(projects)
            }
            if cursor not in positions:
                raise ValidationError("project cursor is not in the current result")
            start = positions[cursor] + 1
        end = len(projects) if limit is None else min(start + limit, len(projects))
        page = projects[start:end]
        return {
            "projects": page,
            "pagination": {
                "total": len(projects),
                "returned": len(page),
                "limit": limit,
                "cursor": cursor,
                "next_cursor": (
                    page[-1]["topic_id"]
                    if page and end < len(projects)
                    else None
                ),
                "has_more": end < len(projects),
            },
        }

    def create_project(
        self,
        *,
        topic_id: str | None = None,
        title: str,
        cluster: str | None = None,
        episode: int | None = None,
        context: str | None = None,
        niche: str | None = None,
        language: str | None = None,
        style: str | None = None,
        target_duration_sec: int | None = None,
    ) -> dict[str, Any]:
        title = _required_text(title, "title")
        if topic_id is None:
            topic_id = self.id_allocator.allocate()
        else:
            topic_id = validate_topic_id(topic_id)
            self.id_allocator.reserve(topic_id)
        topic_dir = init_topic(
            topic_id,
            title=title,
            status="draft",
            niche=_optional_text(niche),
            cluster=cluster,
            episode=episode,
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
        config, privacy_migration_required = self._provider_config_for_settings(
            topic_id
        )
        generation = config.script.generation
        return {
            "topic_id": topic_id,
            "language": config.script.language,
            "style": config.script.style,
            "tone": config.script.tone,
            "target_duration_sec": config.script.target_duration_sec,
            "provider": (
                "local_http"
                if privacy_migration_required
                else generation.provider
            ),
            "model": generation.model,
            "endpoint": generation.endpoint,
            "timeout_sec": generation.timeout_sec,
            "temperature": generation.temperature,
            "remote_consent_host": (
                "" if privacy_migration_required else generation.remote_consent_host
            ),
            "remote_consent": (
                False
                if privacy_migration_required
                else bool(generation.remote_consent_host)
            ),
            "privacy_migration_required": privacy_migration_required,
            "scene_mode": config.script.scene_mode,
            "fixed_scene_count": config.script.fixed_scene_count,
            "max_scenes": config.script.max_scenes,
            "retry_count": config.pipeline.retry_count,
            "quality": _content_quality_settings(config.script.quality),
            "tts": asdict(config.tts),
            "mock_available": True,
            "secrets_exposed": False,
        }

    def _provider_config_for_settings(
        self,
        topic_id: str,
    ) -> tuple[GenerationConfig, bool]:
        topic_path = self._topic_path(topic_id)
        try:
            return load_generation_config(topic_path), False
        except ValidationError as original:
            config_path = topic_path / "config.yaml"
            try:
                raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            except (OSError, UnicodeError, yaml.YAMLError):
                raise original
            if not isinstance(raw, dict):
                raise original
            candidate = deepcopy(raw)
            generation = candidate.get("script", {}).get("generation", {})
            if not isinstance(generation, dict):
                raise original
            provider = generation.get("provider")
            endpoint = generation.get("endpoint")
            if provider != "local_http" or not isinstance(endpoint, str):
                raise original
            hostname = endpoint_hostname(endpoint, "endpoint")
            if is_loopback_hostname(hostname):
                raise original
            generation["provider"] = "remote_http"
            generation["remote_consent_host"] = hostname
            try:
                return GenerationConfig.from_dict(candidate), True
            except ValueError:
                raise original

    def update_provider_settings(
        self,
        topic_id: str,
        *,
        language: str,
        style: str,
        tone: str,
        target_duration_sec: int,
        provider: str,
        model: str,
        endpoint: str,
        timeout_sec: int,
        temperature: float,
        retry_count: int,
        remote_consent: bool = False,
        quality: dict[str, Any] | None = None,
        scene_mode: str | None = None,
        fixed_scene_count: int | None = None,
        max_scenes: int | None = None,
        tts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        topic_dir = self._topic_path(topic_id)
        config_path = topic_dir / "config.yaml"
        try:
            raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"invalid project config: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValidationError("project config root must be an object")
        script = raw.setdefault("script", {})
        if not isinstance(script, dict):
            raise ValidationError("project script config must be an object")
        generation = script.setdefault("generation", {})
        if not isinstance(generation, dict):
            raise ValidationError(
                "project generation config must be an object"
            )
        pipeline = raw.setdefault("pipeline", {})
        if not isinstance(pipeline, dict):
            raise ValidationError("project pipeline config must be an object")
        quality_config = script.setdefault("quality", {})
        if not isinstance(quality_config, dict):
            raise ValidationError("project quality config must be an object")
        tts_config = raw.setdefault("tts", {})
        if not isinstance(tts_config, dict):
            raise ValidationError("project tts config must be an object")
        script.update(
            {
                "language": _required_text(language, "language"),
                "style": _required_text(style, "style"),
                "tone": _required_text(tone, "tone"),
                "target_duration_sec": _bounded_int(
                    target_duration_sec,
                    "target_duration_sec",
                    60,
                    6 * 60 * 60,
                ),
            }
        )
        if scene_mode is not None:
            script.update(
                {
                    "scene_mode": _required_text(scene_mode, "scene_mode"),
                    "fixed_scene_count": fixed_scene_count,
                    "max_scenes": _bounded_int(
                        max_scenes,
                        "max_scenes",
                        1,
                        500,
                    ),
                }
            )
        provider_value = _required_text(provider, "provider")
        endpoint_value = _required_text(endpoint, "endpoint")
        consent_host = generation.get("remote_consent_host", "")
        if provider_value in {"remote_http", "openai"}:
            if remote_consent:
                consent_host = endpoint_hostname(endpoint_value, "endpoint")
        else:
            consent_host = ""
        generation.update(
            {
                "provider": provider_value,
                "model": _required_text(model, "model"),
                "endpoint": endpoint_value,
                "timeout_sec": _bounded_int(
                    timeout_sec,
                    "timeout_sec",
                    1,
                    3600,
                ),
                "temperature": _bounded_number(
                    temperature,
                    "temperature",
                    0,
                    2,
                ),
                "remote_consent_host": consent_host,
            }
        )
        pipeline["retry_count"] = _bounded_int(
            retry_count,
            "retry_count",
            0,
            10,
        )
        if quality is not None:
            if not isinstance(quality, dict):
                raise ValidationError("quality settings must be an object")
            quality_config.update(quality)
        if tts is not None:
            if not isinstance(tts, dict):
                raise ValidationError("tts settings must be an object")
            tts_config.update(tts)
        try:
            GenerationConfig.from_dict(raw)
        except ValueError as exc:
            raise ValidationError(f"invalid project settings: {exc}") from exc
        atomic_write_text(
            config_path,
            yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
        )
        result = self.provider_settings(topic_id)
        result["retry_count"] = load_generation_config(topic_dir).pipeline.retry_count
        return result

    def rename_project(self, topic_id: str, *, title: str) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        title = _required_text(title, "title")
        topic_path = self._topic_path(topic_id) / "topic.yaml"
        metadata = self.topic_document(topic_id)
        metadata["title"] = title
        atomic_write_text(
            topic_path,
            yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True),
        )
        registry = load_registry(self.topics_file)
        registry[topic_id]["title"] = title
        save_registry(registry, self.topics_file)
        return self._project_summary(
            topic_id,
            TopicEntry(**registry[topic_id]),
        )

    def update_tts_settings(
        self,
        topic_id: str,
        settings: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(settings, dict):
            raise ValidationError("tts settings must be an object")
        topic_dir = self._topic_path(topic_id)
        config_path = topic_dir / "config.yaml"
        try:
            raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"invalid project config: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValidationError("project config root must be an object")
        current = raw.setdefault("tts", {})
        if not isinstance(current, dict):
            raise ValidationError("project tts config must be an object")
        current.update(settings)
        try:
            GenerationConfig.from_dict(raw)
        except ValueError as exc:
            raise ValidationError(f"invalid project settings: {exc}") from exc
        atomic_write_text(
            config_path,
            yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
        )
        return self.provider_settings(topic_id)["tts"]

    def duplicate_project(
        self,
        topic_id: str,
        *,
        new_topic_id: str | None = None,
        title: str,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        if new_topic_id is None:
            new_topic_id = self.id_allocator.allocate()
        else:
            new_topic_id = validate_topic_id(new_topic_id)
            self.id_allocator.reserve(new_topic_id)
        title = _required_text(title, "title")
        registry = load_registry(self.topics_file)
        if new_topic_id in registry:
            raise ValidationError(f"project already exists: {new_topic_id}")
        source_data = self._topic_path(topic_id)
        if is_link_like(source_data) or any(
            is_link_like(path) for path in source_data.rglob("*")
        ):
            raise ValidationError(
                "project duplication refuses symbolic links"
            )
        target_data = resolve_topic_path(self.data_dir, new_topic_id)
        target_output = resolve_topic_path(self.output_dir, new_topic_id)
        if target_data.exists() or target_output.exists():
            raise ValidationError("duplicate target directory already exists")
        created: list[Path] = []
        try:
            shutil.copytree(source_data, target_data)
            created.append(target_data)
            metadata_path = target_data / "topic.yaml"
            metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
            if not isinstance(metadata, dict):
                raise ValidationError("duplicated topic metadata is invalid")
            metadata["id"] = new_topic_id
            metadata["title"] = title
            metadata["status"] = "draft"
            metadata["created_at"] = datetime.now(timezone.utc).isoformat()
            atomic_write_text(
                metadata_path,
                yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True),
            )
            source_entry = dict(registry[topic_id])
            source_entry.update(
                {
                    "title": title,
                    "status": "draft",
                    "created_at": metadata["created_at"],
                }
            )
            registry[new_topic_id] = source_entry
            save_registry(registry, self.topics_file)
        except Exception:
            for path in reversed(created):
                if path.is_dir():
                    shutil.rmtree(path)
            raise
        return self._project_summary(
            new_topic_id,
            TopicEntry(**registry[new_topic_id]),
        )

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
                "quality": _content_quality_settings(config.script.quality),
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
                if not path.is_dir() or is_link_like(path):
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
        *,
        last_job: dict[str, Any] | None | object = _LAST_JOB_UNSET,
        data_entries: frozenset[str] | None = None,
        output_entries: frozenset[str] | None = None,
    ) -> dict[str, Any]:
        try:
            data_root, data_snapshot = _project_tree(
                self.data_dir,
                topic_id,
                known_entries=data_entries,
            )
            output_root, output_snapshot = _project_tree(
                self.output_dir,
                topic_id,
                known_entries=output_entries,
            )
        except OSError as exc:
            return _broken_project_summary(
                topic_id,
                entry,
                error=str(exc),
                last_job=(
                    self._last_job(topic_id)
                    if last_job is _LAST_JOB_UNSET
                    else last_job
                ),
            )
        summary: dict[str, Any] = {
            "topic_id": topic_id,
            "title": entry.title,
            "status": entry.status,
            "created_at": entry.created_at,
            "last_modified": latest_modified(data_snapshot, output_snapshot),
            "current_stage": "context",
            "draft_count": 0,
            "stale_count": 0,
            "validation_state": "NOT_GENERATED",
            "last_job": (
                self._last_job(topic_id)
                if last_job is _LAST_JOB_UNSET
                else last_job
            ),
            "error": None,
            "health": "HEALTHY",
            "missing_folder": False,
            "archived": entry.status == "archived",
        }
        if not data_root.is_dir():
            summary["error"] = "Project data directory is missing."
            summary["health"] = "BROKEN"
            summary["missing_folder"] = True
            return summary
        if self.workspace is None:
            return summary
        if not _has_workspace_state(output_root):
            return summary
        cached = self.summary_cache.load(
            topic_id,
            project_created_at=entry.created_at,
            tree_fingerprint=output_snapshot.fingerprint,
        )
        if cached is not None:
            summary.update(cached)
            return summary
        try:
            workspace = self.workspace.get_workspace(
                topic_id,
                topic=entry,
            ).to_dict()
        except (OSError, UnicodeError, ValidationError) as exc:
            summary["error"] = str(exc)
            summary["health"] = "BROKEN"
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
        if summary["stale_count"]:
            summary["health"] = "STALE"
        elif summary["draft_count"]:
            summary["health"] = "DRAFTS"
        self.summary_cache.save(
            topic_id,
            project_created_at=entry.created_at,
            tree_fingerprint=output_snapshot.fingerprint,
            summary={
                field: summary[field]
                for field in (
                    "current_stage",
                    "draft_count",
                    "stale_count",
                    "validation_state",
                    "health",
                )
            },
        )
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


def _directory_entry_names(root: Path) -> frozenset[str] | None:
    """List direct children once so missing project roots avoid repeated probes."""

    try:
        with os.scandir(root) as entries:
            return frozenset(os.path.normcase(entry.name) for entry in entries)
    except FileNotFoundError:
        return frozenset()
    except OSError:
        return None


def _project_tree(
    root: Path,
    topic_id: str,
    *,
    known_entries: frozenset[str] | None,
) -> tuple[Path, TreeSnapshot]:
    if (
        known_entries is not None
        and os.path.normcase(topic_id) not in known_entries
    ):
        return root / topic_id, _MISSING_TREE_SNAPSHOT
    path = resolve_topic_path(root, topic_id)
    return path, scan_tree(path)


def _content_quality_settings(config: Any) -> dict[str, Any]:
    return asdict(config)


def _has_workspace_state(output_root: Path) -> bool:
    candidates = (
        output_root / "text_factory" / "artifacts",
        output_root / "script.txt",
        output_root / "outline.json",
        output_root / "scenes.json",
        output_root / "scene_scripts.json",
        output_root / "text_generation" / "outline_selected.json",
        output_root / "text_generation" / "scenes_selected.json",
        output_root / "text_generation" / "scene_scripts_selected.json",
    )
    return any(path.exists() for path in candidates)


def _broken_project_summary(
    topic_id: str,
    entry: TopicEntry,
    *,
    error: str,
    last_job: Any,
) -> dict[str, Any]:
    return {
        "topic_id": topic_id,
        "title": entry.title,
        "status": entry.status,
        "created_at": entry.created_at,
        "last_modified": None,
        "current_stage": "context",
        "draft_count": 0,
        "stale_count": 0,
        "validation_state": "NOT_GENERATED",
        "last_job": last_job,
        "error": error,
        "health": "BROKEN",
        "missing_folder": False,
        "archived": entry.status == "archived",
    }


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


def _bounded_int(
    value: Any,
    field: str,
    minimum: int,
    maximum: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer")
    if not minimum <= value <= maximum:
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return value


def _bounded_number(
    value: Any,
    field: str,
    minimum: float,
    maximum: float,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number")
    number = float(value)
    if not minimum <= number <= maximum:
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return number
