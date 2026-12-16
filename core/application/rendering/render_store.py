"""Persist render plans and execution results for a project."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.domain.rendering import (
    MediaValidationReport,
    RenderJob,
    RenderManifest,
    RenderPlan,
    RenderedVideoRevision,
    SubtitleRevision,
)
from core.infrastructure.storage.atomic import (
    atomic_publish_files,
    atomic_write_json,
    atomic_write_text,
)
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.path_policy import (
    make_parents,
    native_path,
    path_is_file,
)
from exceptions.validation import ValidationError


class RenderStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def create_job(self, job: RenderJob, plan: RenderPlan) -> None:
        if job.topic != plan.topic or job.plan_sha256 != plan.plan_sha256:
            raise ValidationError("render job does not match render plan")
        root = self._render_root(job.topic)
        job_path = self._job_path(job.topic, job.job_id)
        plan_path = job_path.parent / "plan.json"
        log_path = self._resolve_relative(job.topic, job.log_path, "job log")
        if job_path.exists() or plan_path.exists():
            raise ValidationError(f"render job already exists: {job.job_id}")
        index = self._load_index(job.topic)
        active_id = index.get("active_job_id")
        if isinstance(active_id, str):
            active = self.load_job(job.topic, active_id)
            if active.get("status") in {"queued", "running", "cancelling"}:
                raise ValidationError(f"render job is already active: {active_id}")
        index["job_ids"].append(job.job_id)
        index["active_job_id"] = job.job_id
        index["updated_at"] = job.created_at
        payloads = {
            job_path: _json_text(job.to_dict()),
            plan_path: _json_text(plan.to_dict()),
            log_path: "",
            self._index_path(job.topic): _json_text(index),
        }
        atomic_publish_files(
            {
                path: lambda target, content=content: target.write_text(
                    content,
                    encoding="utf-8",
                )
                for path, content in payloads.items()
            }
        )
        make_parents(root)

    def save_job(self, job: RenderJob) -> None:
        current = self.load_job(job.topic, job.job_id)
        if current.get("plan_sha256") != job.plan_sha256:
            raise ValidationError("render job plan checksum cannot change")
        payload = job.to_dict()
        if (
            current.get("cancellation_requested") is True
            and job.status not in {"cancelled", "failed", "succeeded"}
        ):
            payload["cancellation_requested"] = True
            payload["status"] = "cancelling"
            payload["current_stage"] = "cancelling"
        atomic_write_json(self._job_path(job.topic, job.job_id), payload)
        index = self._load_index(job.topic)
        index["updated_at"] = job.completed_at or job.started_at or job.created_at
        if job.status in {"cancelled", "failed", "succeeded"}:
            if index.get("active_job_id") == job.job_id:
                index["active_job_id"] = None
        atomic_write_json(self._index_path(job.topic), index)

    def load_job(self, topic: str, job_id: str) -> dict[str, Any]:
        return self._read_json(
            self._job_path(topic, job_id),
            f"render job {job_id}",
        )

    def load_plan(self, topic: str, job_id: str) -> dict[str, Any]:
        path = self._job_path(topic, job_id).parent / "plan.json"
        return self._read_json(path, f"render plan for {job_id}")

    def list_jobs(self, topic: str) -> list[dict[str, Any]]:
        index = self._load_index(topic)
        return [self.load_job(topic, job_id) for job_id in index["job_ids"]]

    def append_log(self, topic: str, job_id: str, value: str) -> None:
        if not isinstance(value, str):
            raise ValidationError("render log entry must be a string")
        path = self._job_path(topic, job_id).parent / "log.txt"
        if path_is_file(path):
            with open(native_path(path), "r", encoding="utf-8") as stream:
                existing = stream.read()
        else:
            existing = ""
        atomic_write_text(path, existing + value.rstrip() + "\n")

    def read_log(self, topic: str, job_id: str) -> str:
        path = self._job_path(topic, job_id).parent / "log.txt"
        try:
            with open(native_path(path), "r", encoding="utf-8") as stream:
                return stream.read()
        except (OSError, UnicodeError) as exc:
            raise ValidationError(f"render job log is unavailable: {exc}") from exc

    def request_cancel(self, topic: str, job_id: str, timestamp: str) -> dict[str, Any]:
        value = self.load_job(topic, job_id)
        if value.get("status") in {"cancelled", "failed", "succeeded"}:
            raise ValidationError("completed render job cannot be cancelled")
        value["cancellation_requested"] = True
        value["status"] = "cancelling"
        value["current_stage"] = "cancelling"
        value["updated_at"] = timestamp
        atomic_write_json(self._job_path(topic, job_id), value)
        return value

    def cancellation_requested(self, topic: str, job_id: str) -> bool:
        return self.load_job(topic, job_id).get("cancellation_requested") is True

    def job_work_root(self, topic: str, job_id: str) -> Path:
        return ensure_within_root(
            self._job_path(topic, job_id).parent / "work",
            self._render_root(topic),
        )

    def save_failure(
        self,
        topic: str,
        job_id: str,
        payload: dict[str, Any],
    ) -> None:
        atomic_write_json(
            self._job_path(topic, job_id).parent / "failure.json",
            payload,
        )

    def publish_result(
        self,
        *,
        job_id: str,
        source_video_path: Path,
        source_subtitle_path: Path,
        video_revision: RenderedVideoRevision,
        subtitle_revision: SubtitleRevision,
        validation: MediaValidationReport,
        manifest: RenderManifest,
    ) -> None:
        topic = video_revision.topic
        if not all(
            value == topic
            for value in (subtitle_revision.topic, manifest.topic)
        ):
            raise ValidationError("render result topics do not match")
        with open(native_path(Path(source_video_path)), "rb") as stream:
            video_bytes = stream.read()
        with open(native_path(Path(source_subtitle_path)), "rb") as stream:
            subtitle_bytes = stream.read()
        if hashlib.sha256(video_bytes).hexdigest() != video_revision.output_sha256:
            raise ValidationError("rendered video checksum does not match revision")
        if hashlib.sha256(subtitle_bytes).hexdigest() != subtitle_revision.content_sha256:
            raise ValidationError("subtitle checksum does not match revision")
        target_video = self._resolve_relative(
            topic,
            video_revision.output_path,
            "rendered video",
        )
        target_manifest = self._resolve_relative(
            topic,
            video_revision.command_manifest_path,
            "render manifest",
        )
        target_revision = target_video.parent / "revision.json"
        target_validation = target_video.parent / "media_validation.json"
        target_subtitle = self._resolve_relative(
            topic,
            subtitle_revision.source_path,
            "subtitle revision",
        )
        target_subtitle_metadata = target_subtitle.parent / "revision.json"
        for path in (
            target_video,
            target_manifest,
            target_revision,
            target_validation,
        ):
            if path.exists():
                raise ValidationError(
                    f"rendered video revision already exists: {video_revision.video_revision_id}"
                )
        files: dict[Path, Any] = {
            target_video: lambda path: path.write_bytes(video_bytes),
            target_manifest: lambda path: path.write_text(
                _json_text(manifest.to_dict()),
                encoding="utf-8",
            ),
            target_revision: lambda path: path.write_text(
                _json_text(video_revision.to_dict()),
                encoding="utf-8",
            ),
            target_validation: lambda path: path.write_text(
                _json_text(validation.to_dict()),
                encoding="utf-8",
            ),
        }
        if target_subtitle.is_file():
            with open(native_path(target_subtitle), "rb") as stream:
                subtitle_digest = hashlib.sha256(stream.read()).hexdigest()
            if subtitle_digest != subtitle_revision.content_sha256:
                raise ValidationError("existing subtitle revision checksum mismatch")
        else:
            files[target_subtitle] = lambda path: path.write_bytes(subtitle_bytes)
            files[target_subtitle_metadata] = lambda path: path.write_text(
                _json_text(subtitle_revision.to_dict()),
                encoding="utf-8",
            )
        index = self._load_index(topic)
        index["video_revision_ids"].append(video_revision.video_revision_id)
        index["subtitle_revision_ids"] = list(
            dict.fromkeys(
                [
                    *index["subtitle_revision_ids"],
                    subtitle_revision.subtitle_revision_id,
                ]
            )
        )
        index["job_results"][job_id] = video_revision.video_revision_id
        if validation.valid:
            index["current_video_revision_id"] = video_revision.video_revision_id
            index["current_subtitle_revision_id"] = subtitle_revision.subtitle_revision_id
            index["current_manifest_id"] = manifest.manifest_id
        index["updated_at"] = manifest.completed_at
        files[self._index_path(topic)] = lambda path: path.write_text(
            _json_text(index),
            encoding="utf-8",
        )
        atomic_publish_files(files)

    def workspace(self, topic: str) -> dict[str, Any]:
        index = self._load_index(topic)
        revisions = [
            self.load_video_revision(topic, revision_id)
            for revision_id in index["video_revision_ids"]
        ]
        current_id = index.get("current_video_revision_id")
        current = next(
            (
                value
                for value in revisions
                if value.get("video_revision_id") == current_id
            ),
            None,
        )
        validation = (
            self.load_validation(topic, current_id)
            if isinstance(current_id, str)
            else None
        )
        manifest = (
            self.load_manifest(topic, current_id)
            if isinstance(current_id, str)
            else None
        )
        return {
            "schema_version": 1,
            "topic": validate_topic_id(topic),
            "active_job_id": index.get("active_job_id"),
            "jobs": self.list_jobs(topic),
            "video_revisions": revisions,
            "current_video_revision": current,
            "current_subtitle_revision_id": index.get(
                "current_subtitle_revision_id"
            ),
            "current_manifest_id": index.get("current_manifest_id"),
            "validation": validation,
            "manifest": manifest,
            "updated_at": index.get("updated_at"),
        }

    def load_video_revision(self, topic: str, revision_id: str) -> dict[str, Any]:
        path = self._render_root(topic) / "revisions" / validate_topic_id(revision_id) / "revision.json"
        return self._read_json(path, f"video revision {revision_id}")

    def load_validation(self, topic: str, revision_id: str) -> dict[str, Any]:
        path = self._render_root(topic) / "revisions" / validate_topic_id(revision_id) / "media_validation.json"
        return self._read_json(path, f"media validation {revision_id}")

    def load_manifest(self, topic: str, revision_id: str) -> dict[str, Any]:
        revision = self.load_video_revision(topic, revision_id)
        path = self._resolve_relative(
            topic,
            revision["command_manifest_path"],
            "render manifest",
        )
        return self._read_json(path, f"render manifest {revision_id}")

    def video_path(self, topic: str, revision_id: str | None = None) -> Path:
        index = self._load_index(topic)
        selected = revision_id or index.get("current_video_revision_id")
        if not isinstance(selected, str):
            raise ValidationError("validated rendered video is unavailable")
        revision = self.load_video_revision(topic, selected)
        path = self._resolve_relative(topic, revision["output_path"], "rendered video")
        if not path.is_file() or _sha256_file(path) != revision.get("output_sha256"):
            raise ValidationError("rendered video is missing or has the wrong checksum")
        return path

    def subtitle_path(self, topic: str, revision_id: str | None = None) -> Path:
        index = self._load_index(topic)
        selected = revision_id or index.get("current_subtitle_revision_id")
        if not isinstance(selected, str):
            raise ValidationError("subtitle revision is unavailable")
        path = self._render_root(topic) / "subtitles" / validate_topic_id(selected) / "final.srt"
        metadata = self._read_json(path.parent / "revision.json", f"subtitle revision {selected}")
        if not path.is_file() or _sha256_file(path) != metadata.get("content_sha256"):
            raise ValidationError("subtitle revision is missing or has the wrong checksum")
        return path

    def _render_root(self, topic: str) -> Path:
        output_root = resolve_topic_path(self.output_dir, validate_topic_id(topic))
        return ensure_within_root(
            output_root / "text_factory" / "render",
            output_root,
        )

    def _resolve_relative(self, topic: str, value: str, label: str) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(f"{label} path must be non-empty")
        candidate = Path(value)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValidationError(f"{label} path must be safe and relative")
        return ensure_within_root(
            self._render_root(topic) / candidate,
            self._render_root(topic),
        )

    def _job_path(self, topic: str, job_id: str) -> Path:
        return self._render_root(topic) / "jobs" / validate_topic_id(job_id) / "job.json"

    def _index_path(self, topic: str) -> Path:
        return self._render_root(topic) / "index.json"

    def _load_index(self, topic: str) -> dict[str, Any]:
        path = self._index_path(topic)
        if not path.is_file():
            return {
                "schema_version": 1,
                "job_ids": [],
                "active_job_id": None,
                "job_results": {},
                "video_revision_ids": [],
                "subtitle_revision_ids": [],
                "current_video_revision_id": None,
                "current_subtitle_revision_id": None,
                "current_manifest_id": None,
                "updated_at": None,
            }
        value = self._read_json(path, "render index")
        required_lists = ("job_ids", "video_revision_ids", "subtitle_revision_ids")
        if value.get("schema_version") != 1 or not all(
            isinstance(value.get(key), list) for key in required_lists
        ) or not isinstance(value.get("job_results"), dict):
            raise ValidationError("render index structure is invalid")
        return value

    @staticmethod
    def _read_json(path: Path, label: str) -> dict[str, Any]:
        try:
            with open(native_path(path), "r", encoding="utf-8") as stream:
                value = json.load(stream)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid {label}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError(f"invalid {label}: root must be an object")
        return value


def _json_text(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
