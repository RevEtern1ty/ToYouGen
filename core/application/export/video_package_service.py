from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_json,
)
from core.infrastructure.storage.paths import BASE_DIR, DATA_DIR, OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.products.etsy.generate_markdown import build_markdown
from core.service.quality_report_service import QualityReportService
from exceptions.validation import ValidationError


READINESS_READY = "READY"
READINESS_WARNINGS = "READY_WITH_WARNINGS"
READINESS_NOT_READY = "NOT_READY"
MANUAL_ATTACHMENTS = {
    "final_voiceover": "audio/imported/final_voiceover",
    "scene_audio": "audio/imported",
    "scene_image": "visuals/imported",
    "thumbnail": "visuals/imported/thumbnail",
    "subtitles": "subtitles/subtitles",
}


@dataclass(frozen=True)
class VideoPackageResult:
    topic: str
    export_id: str
    path: str
    manifest_path: str
    publish_readiness: str
    missing_assets: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "export_id": self.export_id,
            "path": self.path,
            "manifest_path": self.manifest_path,
            "publish_readiness": self.publish_readiness,
            "missing_assets": list(self.missing_assets),
        }


class VideoPackageService:
    def __init__(
        self,
        output_dir: Path | None = None,
        data_dir: Path | None = None,
        exports_dir: Path | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.exports_dir = (
            Path(exports_dir) if exports_dir is not None else BASE_DIR / "exports"
        )
        self.revisions = RevisionStore(self.output_dir)
        self.approvals = ApprovalStore(self.output_dir)
        self.resolver = ArtifactResolutionService(self.output_dir)
        self.prompts = PromptTemplateStore(self.output_dir)

    def build(self, topic: str, *, export_id: str | None = None) -> VideoPackageResult:
        topic_id = validate_topic_id(topic)
        export_id = export_id or _new_export_id()
        _validate_export_id(export_id)
        destination = ensure_within_root(
            self.exports_dir / topic_id / export_id,
            self.exports_dir,
        )
        if destination.exists():
            raise ValidationError(f"Export already exists: {export_id}")

        approved, resolution_errors = self._approved_artifacts(topic_id)
        quality = QualityReportService(self.output_dir).load_quality_report(
            topic_id,
            target="approved",
        )
        prompt_revisions = self._active_prompts(topic_id)

        def create(staging: Path) -> None:
            self._write_script_files(staging, topic_id, approved)
            self._write_prompt_files(staging, topic_id, prompt_revisions)
            self._write_quality_files(staging, topic_id)
            self._write_manual_asset_scaffold(staging, approved)
            self._write_project_files(staging, topic_id, approved)
            manifest = self._manifest(
                staging,
                topic_id,
                export_id,
                approved,
                prompt_revisions,
                quality,
                resolution_errors,
            )
            atomic_write_json(staging / "manifest.json", manifest)

        atomic_publish_directory(destination, create)
        manifest = _read_json(destination / "manifest.json")
        return VideoPackageResult(
            topic=topic_id,
            export_id=export_id,
            path=str(destination),
            manifest_path=str(destination / "manifest.json"),
            publish_readiness=manifest["publish_readiness"],
            missing_assets=tuple(manifest["missing_assets"]),
        )

    def attach_manual_asset(
        self,
        topic: str,
        export_id: str,
        *,
        asset_type: str,
        source: Path,
        scene_id: str | None = None,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic)
        _validate_export_id(export_id)
        if asset_type not in MANUAL_ATTACHMENTS:
            raise ValidationError(
                "asset_type must be one of: " + ", ".join(sorted(MANUAL_ATTACHMENTS))
            )
        source_path = Path(source)
        if not source_path.is_file():
            raise ValidationError(f"Attachment file not found: {source_path}")
        package = ensure_within_root(
            self.exports_dir / topic_id / export_id,
            self.exports_dir,
        )
        if not package.is_dir():
            raise ValidationError(f"Export package not found: {export_id}")
        stem = Path(MANUAL_ATTACHMENTS[asset_type])
        if scene_id:
            _validate_export_id(scene_id)
            relative = stem / f"{scene_id}{source_path.suffix.lower()}"
        else:
            relative = Path(f"{stem}{source_path.suffix.lower()}")
        target = ensure_within_root(
            package / relative,
            package,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, target)
        manifest_path = package / "manifest.json"
        manifest = _read_json(manifest_path)
        manifest = self._refresh_manifest_files(package, manifest)
        atomic_write_json(manifest_path, manifest)
        return {
            "topic": topic_id,
            "export_id": export_id,
            "asset_type": asset_type,
            "path": str(target),
            "publish_readiness": manifest["publish_readiness"],
            "missing_assets": manifest["missing_assets"],
        }

    def _approved_artifacts(
        self,
        topic: str,
    ) -> tuple[dict[str, Any], list[str]]:
        approved: dict[str, Any] = {}
        errors = []
        for name, ref in (
            ("outline", ArtifactRef(ArtifactKind.OUTLINE)),
            ("scenes", ArtifactRef(ArtifactKind.SCENES)),
            ("final_script", ArtifactRef(ArtifactKind.FINAL_SCRIPT)),
        ):
            try:
                approved[name] = self.resolver.resolve(
                    topic,
                    ref,
                    require_approval=True,
                )
            except ValidationError as exc:
                errors.append(str(exc))
        scene_scripts = {}
        scenes = approved.get("scenes")
        if scenes:
            for scene in scenes.content.get("scenes", []):
                scene_id = str(scene.get("id") or "").strip()
                if not scene_id:
                    continue
                try:
                    scene_scripts[scene_id] = self.resolver.resolve(
                        topic,
                        ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
                        require_approval=True,
                    )
                except ValidationError as exc:
                    errors.append(str(exc))
        approved["scene_scripts"] = scene_scripts
        return approved, errors

    def _active_prompts(self, topic: str) -> list[dict[str, Any]]:
        active = []
        for stage in PromptStage:
            pointer = self.prompts.current_pointer_path(topic, stage)
            if pointer.is_file():
                active.append(self.prompts.load_current_revision(topic, stage).to_dict())
        return active

    def _write_script_files(
        self,
        root: Path,
        topic: str,
        approved: dict[str, Any],
    ) -> None:
        script_root = root / "script"
        scripts_root = script_root / "scene_scripts"
        scripts_root.mkdir(parents=True, exist_ok=True)
        final = approved.get("final_script")
        if final:
            text = str(final.content).rstrip() + "\n"
            (script_root / "final_script.txt").write_text(text, encoding="utf-8")
            (script_root / "final_script.md").write_text(
                build_markdown(topic, text),
                encoding="utf-8",
            )
        scenes = approved.get("scenes")
        atomic_write_json(
            script_root / "scenes.json",
            scenes.content if scenes else {"topic": topic, "scenes": []},
        )
        for scene_id, resolved in approved["scene_scripts"].items():
            atomic_write_json(scripts_root / f"{scene_id}.json", resolved.content)

    def _write_prompt_files(
        self,
        root: Path,
        topic: str,
        prompt_revisions: list[dict[str, Any]],
    ) -> None:
        prompt_root = root / "prompts"
        rendered_target = prompt_root / "rendered_prompts"
        rendered_target.mkdir(parents=True, exist_ok=True)
        atomic_write_json(
            prompt_root / "active_prompt_revisions.json",
            {"topic": topic, "revisions": prompt_revisions},
        )
        rendered_source = self.prompts.render_root(topic)
        if rendered_source.is_dir():
            for path in rendered_source.rglob("*"):
                if path.is_file():
                    relative = path.relative_to(rendered_source)
                    target = ensure_within_root(rendered_target / relative, rendered_target)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, target)

    def _write_quality_files(self, root: Path, topic: str) -> None:
        quality_root = root / "quality"
        quality_root.mkdir(parents=True, exist_ok=True)
        filenames = {
            "script_validation.json": "validation_report.json",
            "script_fact_report.json": "fact_check_report.json",
        }
        for filename, package_name in filenames.items():
            source = self.output_dir / topic / filename
            if source.is_file():
                shutil.copy2(source, quality_root / package_name)

    def _write_manual_asset_scaffold(
        self,
        root: Path,
        approved: dict[str, Any],
    ) -> None:
        for directory in ("audio/imported", "visuals/imported", "subtitles", "metadata"):
            (root / directory).mkdir(parents=True, exist_ok=True)
        (root / "audio" / "README.txt").write_text(
            "Attach a final voiceover or per-scene audio under audio/imported.\n",
            encoding="utf-8",
        )
        (root / "visuals" / "README.txt").write_text(
            "Attach scene images and a thumbnail under visuals/imported.\n",
            encoding="utf-8",
        )
        scenes = approved.get("scenes")
        scene_items = scenes.content.get("scenes", []) if scenes else []
        atomic_write_json(
            root / "visuals" / "scene_manifest.json",
            {
                "scenes": [
                    {
                        "scene_id": scene.get("id"),
                        "title": scene.get("title"),
                        "required_visuals": scene.get("image_count", 1),
                    }
                    for scene in scene_items
                ]
            },
        )
        atomic_write_json(
            root / "subtitles" / "subtitle_segments.json",
            {"segments": []},
        )
        atomic_write_json(
            root / "metadata" / "youtube_metadata.json",
            {"title": "", "description": "", "tags": []},
        )
        atomic_write_json(root / "metadata" / "sources.json", {"sources": []})
        (root / "metadata" / "credits.txt").write_text("", encoding="utf-8")

    def _write_project_files(
        self,
        root: Path,
        topic: str,
        approved: dict[str, Any],
    ) -> None:
        project_root = root / "project"
        project_root.mkdir(parents=True, exist_ok=True)
        topic_file = self.data_dir / topic / "topic.yaml"
        topic_payload = (
            {"topic": topic, "source": topic_file.read_text(encoding="utf-8")}
            if topic_file.is_file()
            else {"topic": topic}
        )
        atomic_write_json(project_root / "topic.json", topic_payload)
        config = load_generation_config(self.data_dir / topic)
        atomic_write_json(project_root / "effective_config.json", asdict(config))
        atomic_write_json(
            project_root / "approved_revisions.json",
            {
                name: (
                    {
                        scene_id: item.target_id
                        for scene_id, item in value.items()
                    }
                    if isinstance(value, dict)
                    else value.target_id
                )
                for name, value in approved.items()
                if value
            },
        )

    def _manifest(
        self,
        root: Path,
        topic: str,
        export_id: str,
        approved: dict[str, Any],
        prompts: list[dict[str, Any]],
        quality: dict[str, Any],
        resolution_errors: list[str],
    ) -> dict[str, Any]:
        approved_ids = {
            name: (
                {scene_id: item.target_id for scene_id, item in value.items()}
                if isinstance(value, dict)
                else value.target_id
            )
            for name, value in approved.items()
            if value
        }
        content_hashes = {
            name: (
                {scene_id: item.content_sha256 for scene_id, item in value.items()}
                if isinstance(value, dict)
                else value.content_sha256
            )
            for name, value in approved.items()
            if value
        }
        manifest = {
            "schema_version": 1,
            "export_id": export_id,
            "topic_id": topic,
            "created_at": _utc_now(),
            "approved_revision_ids": approved_ids,
            "content_hashes": content_hashes,
            "prompt_revisions": [
                {"stage": item["stage"], "revision_id": item["revision_id"]}
                for item in prompts
            ],
            "provider_model_metadata": self._provider_metadata(topic, approved),
            "included_files": [],
            "missing_assets": [],
            "validation_state": _quality_state(quality["validation"]),
            "fact_check_state": _quality_state(quality["fact_check"]),
            "publish_readiness": READINESS_NOT_READY,
            "blocking_reasons": resolution_errors,
        }
        return self._refresh_manifest_files(root, manifest)

    def _provider_metadata(
        self,
        topic: str,
        approved: dict[str, Any],
    ) -> list[dict[str, Any]]:
        result = []
        values = []
        for value in approved.values():
            values.extend(value.values() if isinstance(value, dict) else [value])
        for resolved in values:
            if not resolved or resolved.target_kind != "revision":
                continue
            revision = self.revisions.load_revision(
                topic,
                resolved.artifact_ref,
                resolved.target_id,
            )
            result.append(
                {
                    "artifact": resolved.artifact_ref.to_dict(),
                    "revision_id": revision.revision_id,
                    "prompt_revision_id": revision.prompt_revision_id,
                    "generation_run_id": revision.generation_run_id,
                    "provider": revision.provider,
                    "model": revision.model,
                    "configuration_sha256": revision.metadata.get(
                        "configuration_sha256"
                    ),
                    "render_id": revision.metadata.get("render_id"),
                }
            )
        return result

    def _refresh_manifest_files(
        self,
        root: Path,
        manifest: dict[str, Any],
    ) -> dict[str, Any]:
        files = [
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": _file_sha256(path),
                "size_bytes": path.stat().st_size,
            }
            for path in sorted(root.rglob("*"))
            if path.is_file() and path.name != "manifest.json"
        ]
        manifest["included_files"] = files
        paths = {item["path"] for item in files}
        missing = []
        if not any(path.startswith("audio/imported/final_voiceover.") for path in paths):
            missing.append("final_voiceover")
        if not any(path.startswith("visuals/imported/thumbnail.") for path in paths):
            missing.append("thumbnail")
        if not any(
            path.startswith("visuals/imported/") and "thumbnail" not in path
            for path in paths
        ):
            missing.append("scene_visuals")
        manifest["missing_assets"] = missing
        blockers = list(manifest.get("blocking_reasons") or [])
        if manifest.get("validation_state") != "current":
            blockers.append("current validation report is required")
        if manifest.get("fact_check_state") != "current":
            blockers.append("current fact-check report is required")
        manifest["blocking_reasons"] = sorted(set(blockers))
        if blockers:
            manifest["publish_readiness"] = READINESS_NOT_READY
        elif missing:
            manifest["publish_readiness"] = READINESS_WARNINGS
        else:
            manifest["publish_readiness"] = READINESS_READY
        return manifest


def _quality_state(section: dict[str, Any]) -> str:
    if not section.get("exists"):
        return "missing"
    return (
        "current"
        if section.get("binding", {}).get("is_current_for_target")
        else "stale"
    )


def _new_export_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"export_{stamp}_{uuid4().hex[:8]}"


def _validate_export_id(value: str) -> str:
    text = str(value or "").strip()
    if not text or any(
        character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
        for character in text
    ):
        raise ValidationError("Invalid export or scene identifier")
    return text


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )
