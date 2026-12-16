"""Check export readiness and assemble a versioned video delivery package."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.application.audio import AudioStore
from core.application.assets import ManualAssetService
from core.application.config.generation_config_loader import load_generation_config
from core.application.projects import ProjectService
from core.application.topic.validation import resolve_topic_path
from core.application.rendering import RenderStore
from core.application.visuals import VisualStore
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.export_readiness import (
    ExportReadinessContract,
    ExportReadinessError,
    QualityOverride,
    ReadinessBlocker,
)
from core.domain.prompts import PromptStage
from core.infrastructure.storage.atomic import atomic_publish_directory
from core.infrastructure.storage.paths import (
    DATA_DIR,
    EXPORTS_DIR,
    OUTPUT_DIR,
    ensure_within_root,
)
from core.infrastructure.storage.quality_report_store import QualityReportStore
from core.production.content.content_quality_analyzer import ANALYZER_VERSION
from core.production.content.script_fact_check.models import (
    FACT_REPORT_SCHEMA_VERSION,
    MATCHER_VERSION,
)
from exceptions.validation import ValidationError


_EXPORT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_PLACEHOLDER_RE = re.compile(
    r"\{\{[^}]+\}\}|\[(?:TODO|PLACEHOLDER)\]",
    re.IGNORECASE,
)


class FirstVideoExportService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        exports_dir: Path | None = None,
        workspace_service: TopicWorkspaceService | None = None,
        project_service: ProjectService | None = None,
        asset_service: ManualAssetService | None = None,
        audio_store: AudioStore | None = None,
        visual_store: VisualStore | None = None,
        render_store: RenderStore | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.exports_dir = (
            Path(exports_dir) if exports_dir is not None else EXPORTS_DIR
        )
        if workspace_service is None:
            raise ValueError("workspace_service is required")
        self.workspace = workspace_service
        self.projects = project_service or ProjectService(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            workspace_service=self.workspace,
        )
        self.assets = asset_service or ManualAssetService(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            workspace_service=self.workspace,
        )
        self.audio = audio_store or AudioStore(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
        )
        self.visuals = visual_store or VisualStore(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
        )
        self.renders = render_store or RenderStore(self.output_dir)
        self.reports = QualityReportStore(self.output_dir)

    def readiness(self, topic_id: str) -> dict[str, Any]:
        return self._readiness_contract(topic_id).to_dict()

    def _readiness_contract(
        self,
        topic_id: str,
        *,
        quality_override: dict[str, Any] | None = None,
    ) -> ExportReadinessContract:
        workspace = self.workspace.get_workspace(topic_id).to_dict()
        assets = self.assets.list_assets(topic_id)
        audio_manifest = self.audio.load_manifest(topic_id)
        visual_manifest = self.visuals.load_manifest(topic_id)
        approved_final_text = self._approved_final_text(
            topic_id,
            workspace,
        )
        selected_scenes = self._selected_scenes(topic_id, workspace)
        scene_ids = [
            str(scene["id"])
            for scene in selected_scenes.get("scenes", [])
            if isinstance(scene, dict) and scene.get("id")
        ]
        approved_final_revision_id = workspace["final_script"]["summary"][
            "approved_revision_id"
        ]
        approved_content_sha256 = workspace["final_script"]["summary"].get(
            "approved_content_sha256"
        )
        rendered_video = self._current_validated_render(
            topic_id,
            approved_final_revision_id,
        )
        maximum_duration = load_generation_config(
            resolve_topic_path(self.data_dir, topic_id)
        ).video.max_duration_sec
        rendered_duration = _render_duration(rendered_video)
        rendered_duration_ready = bool(
            rendered_video is not None
            and rendered_duration is not None
            and rendered_duration <= maximum_duration
        )
        versioned_audio_ready = self._versioned_audio_ready(
            topic_id,
            audio_manifest,
            scene_ids,
        )
        checks = _readiness_checks(
            workspace,
            assets,
            approved_final_text=approved_final_text or "",
            scene_ids=scene_ids,
            versioned_audio_ready=versioned_audio_ready,
            visual_manifest=visual_manifest,
            rendered_video_ready=rendered_video is not None,
            rendered_duration_ready=rendered_duration_ready,
        )
        quality_checks, quality_blockers = self._quality_gate(
            topic_id,
            approved_final_revision_id,
            approved_content_sha256,
        )
        quality_keys = {
            "script.validation",
            "script.fact_check",
            "script.content_quality",
        }
        checks = [item for item in checks if item["key"] not in quality_keys]
        checks[2:2] = quality_checks
        blockers = [
            *_check_blockers(
                checks,
                revision_id=approved_final_revision_id,
            ),
            *quality_blockers,
        ]
        hard_blockers = [item for item in blockers if item.severity == "error"]
        warning_blockers = [
            item for item in blockers if item.severity == "warning"
        ]
        parsed_override: QualityOverride | None = None
        approved_codes: tuple[str, ...] = ()
        if quality_override is not None:
            if not approved_final_revision_id:
                raise ValidationError(
                    "quality_override cannot be used without an approved script"
                )
            parsed_override = QualityOverride.from_dict(
                quality_override,
                expected_revision_id=approved_final_revision_id,
                allowed_blocker_codes={item.code for item in warning_blockers},
            )
            approved_codes = parsed_override.blocker_codes
        if hard_blockers:
            status = "NOT_READY"
            gate_state = "blocked"
        elif warning_blockers:
            status = "READY_WITH_WARNINGS"
            gate_state = (
                "passed_with_human_override"
                if parsed_override is not None
                else "warnings_require_approval"
            )
        else:
            status = "READY"
            gate_state = "automatically_passed"
        return ExportReadinessContract(
            topic_id=topic_id,
            status=status,
            checks=tuple(checks),
            blockers=tuple(blockers),
            approved_warning_codes=approved_codes,
            quality_gate_state=gate_state,
            quality_override=parsed_override,
        )

    def create_export(
        self,
        topic_id: str,
        *,
        export_id: str | None = None,
        quality_override: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        workspace = self.workspace.get_workspace(topic_id).to_dict()
        if workspace["final_script"]["final_script"] is None:
            raise ValidationError(
                "a final script is required before export"
            )
        export_id = export_id or _new_export_id()
        if not _EXPORT_ID_RE.fullmatch(export_id):
            raise ValidationError("export_id is not storage-safe")
        topic_root = ensure_within_root(
            self.exports_dir / topic_id,
            self.exports_dir,
        )
        export_root = ensure_within_root(
            topic_root / export_id,
            topic_root,
        )
        if export_root.exists():
            raise ValidationError(f"export already exists: {export_id}")
        readiness_contract = self._readiness_contract(
            topic_id,
            quality_override=quality_override,
        )
        readiness = readiness_contract.to_dict()
        if readiness_contract.status == "NOT_READY":
            missing = ", ".join(readiness["missing_required"])
            raise ExportReadinessError(
                readiness_contract,
                f"export is not ready; blocking checks: {missing}",
            )
        if (
            readiness_contract.status == "READY_WITH_WARNINGS"
            and readiness_contract.quality_override is None
        ):
            raise ExportReadinessError(
                readiness_contract,
                "export warnings require an explicit quality_override",
            )
        assets = self.assets.list_assets(topic_id)
        atomic_publish_directory(
            export_root,
            lambda staging: self._build(
                staging,
                topic_id,
                export_id,
                workspace,
                assets,
                readiness,
            ),
            replace_existing=False,
        )
        return self.get_export(topic_id, export_id)

    def _quality_gate(
        self,
        topic_id: str,
        revision_id: str | None,
        content_sha256: str | None,
    ) -> tuple[list[dict[str, Any]], list[ReadinessBlocker]]:
        artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        checks: list[dict[str, Any]] = []
        blockers: list[ReadinessBlocker] = []

        validation_reports = self.reports.list_validation(topic_id, artifact_ref)
        validation = _latest_matching(
            validation_reports,
            revision_id,
            content_sha256,
        )
        validation_ok = validation is not None and validation.status == "passed"
        checks.append(
            _check(
                "script.validation",
                "Script",
                "Fresh validation passed",
                validation_ok,
                required=True,
            )
        )
        if validation is None:
            blockers.append(
                _quality_blocker(
                    "VALIDATION_REPORT_MISSING"
                    if not validation_reports
                    else "VALIDATION_REPORT_STALE",
                    "Fresh validation report is required.",
                    "Run validation for the approved final-script revision.",
                    revision_id,
                )
            )
        elif validation.status != "passed":
            blockers.append(
                _quality_blocker(
                    "VALIDATION_FAILED",
                    "The current validation report did not pass.",
                    "Resolve validation errors and run validation again.",
                    revision_id,
                )
            )

        fact_reports = self.reports.list_fact_checks(topic_id, artifact_ref)
        fact = _latest_matching(fact_reports, revision_id, content_sha256)
        fact_ok = False
        if fact is None:
            blockers.append(
                _quality_blocker(
                    "FACT_REPORT_MISSING" if not fact_reports else "FACT_REPORT_STALE",
                    "A fresh fact-check report is required.",
                    "Run fact-check for the approved final-script revision.",
                    revision_id,
                )
            )
        else:
            details = fact.details
            fact_schema_ok = (
                fact.validator_version == "offline-local-fact-check/2"
                and details.get("fact_schema_version") == FACT_REPORT_SCHEMA_VERSION
                and details.get("matcher_version") == MATCHER_VERSION
                and details.get("revision_id") == revision_id
                and details.get("content_sha256") == content_sha256
                and details.get("freshness_status") == "current"
            )
            if not fact_schema_ok:
                blockers.append(
                    _quality_blocker(
                        "FACT_REPORT_SCHEMA_UNSUPPORTED",
                        "The fact-check report uses an unsupported or incomplete schema.",
                        "Run the current multilingual fact checker again.",
                        revision_id,
                    )
                )
            extraction_suspicious = bool(
                fact.metrics.get("extraction_suspicious")
                or details.get("extraction_metrics", {}).get("suspicious")
            )
            if extraction_suspicious:
                blockers.append(
                    _quality_blocker(
                        "FACT_EXTRACTION_SUSPICIOUS",
                        "Factual claim extraction coverage is suspiciously low.",
                        "Review claim extraction and rerun fact-check.",
                        revision_id,
                    )
                )
            contradicted = int(fact.metrics.get("contradicted") or 0)
            insufficient = int(fact.metrics.get("insufficient") or 0)
            if contradicted:
                blockers.append(
                    _quality_blocker(
                        "FACT_CONTRADICTION",
                        f"Contradicted factual claims remain: {contradicted}.",
                        "Correct or remove every contradicted claim.",
                        revision_id,
                    )
                )
            if insufficient:
                blockers.append(
                    _quality_blocker(
                        "FACT_EVIDENCE_INSUFFICIENT",
                        f"Claims with insufficient evidence remain: {insufficient}.",
                        "Add reliable local evidence or revise the claims.",
                        revision_id,
                    )
                )
            fact_ok = bool(
                fact_schema_ok
                and not extraction_suspicious
                and not contradicted
                and not insufficient
                and fact.status == "passed"
            )
            if not fact_ok and not any(
                item.code.startswith("FACT_") for item in blockers
            ):
                blockers.append(
                    _quality_blocker(
                        "FACT_REPORT_NOT_PASSED",
                        "The current fact-check report did not pass.",
                        "Resolve the report blockers and run fact-check again.",
                        revision_id,
                    )
                )
        checks.append(
            _check(
                "script.fact_check",
                "Script",
                "Fresh multilingual fact-check passed",
                fact_ok,
                required=True,
            )
        )

        content_reports = self.reports.list_content_quality(topic_id, artifact_ref)
        content = _latest_matching(content_reports, revision_id, content_sha256)
        content_ok = False
        if content is None:
            blockers.append(
                _quality_blocker(
                    "CONTENT_REPORT_MISSING"
                    if not content_reports
                    else "CONTENT_REPORT_STALE",
                    "A fresh content-quality report is required.",
                    "Run content-quality analysis for the approved script.",
                    revision_id,
                )
            )
        elif content.validator_version != ANALYZER_VERSION:
            blockers.append(
                _quality_blocker(
                    "CONTENT_REPORT_SCHEMA_UNSUPPORTED",
                    "The content-quality report uses an unsupported analyzer version.",
                    "Run the current locale-aware content analyzer again.",
                    revision_id,
                )
            )
        elif content.status == "blocked" or content.blockers:
            blockers.append(
                _quality_blocker(
                    "CONTENT_QUALITY_BLOCKED",
                    "The current content-quality report contains blockers.",
                    "Resolve every content-quality blocker and rerun analysis.",
                    revision_id,
                )
            )
        else:
            content_ok = content.status in {"passed", "warning"}
            if content.warnings:
                blockers.append(
                    _quality_blocker(
                        "CONTENT_QUALITY_WARNINGS",
                        f"Content-quality warnings require approval: {len(content.warnings)}.",
                        "Review the warnings and provide an explicit quality_override.",
                        revision_id,
                        severity="warning",
                    )
                )
        checks.append(
            _check(
                "script.content_quality",
                "Script",
                "Fresh locale-aware content quality completed",
                content_ok,
                required=True,
            )
        )
        return checks, blockers

    def list_exports(self, topic_id: str) -> dict[str, Any]:
        topic_root = ensure_within_root(
            self.exports_dir / topic_id,
            self.exports_dir,
        )
        exports: list[dict[str, Any]] = []
        if topic_root.is_dir():
            for path in sorted(topic_root.iterdir(), reverse=True):
                manifest = path / "manifest.json"
                if not path.is_dir() or not manifest.is_file():
                    continue
                value = _read_json(manifest)
                exports.append(
                    {
                        "export_id": value.get("export_id"),
                        "created_at": value.get("created_at"),
                        "publish_readiness_status": value.get(
                            "publish_readiness_status"
                        ),
                        "included_file_count": len(
                            value.get("included_files", [])
                        ),
                    }
                )
        return {"topic_id": topic_id, "exports": exports}

    def get_export(
        self,
        topic_id: str,
        export_id: str,
    ) -> dict[str, Any]:
        if not _EXPORT_ID_RE.fullmatch(export_id):
            raise ValidationError("export_id is not storage-safe")
        topic_root = ensure_within_root(
            self.exports_dir / topic_id,
            self.exports_dir,
        )
        root = ensure_within_root(topic_root / export_id, topic_root)
        manifest_path = root / "manifest.json"
        if not manifest_path.is_file():
            raise ValidationError(f"export not found: {export_id}")
        manifest = _read_json(manifest_path)
        return {
            "topic_id": topic_id,
            "export_id": export_id,
            "path": str(root),
            "manifest": manifest,
        }

    def _build(
        self,
        root: Path,
        topic_id: str,
        export_id: str,
        workspace: dict[str, Any],
        assets: dict[str, Any],
        readiness: dict[str, Any],
    ) -> None:
        approved = self._approved_revisions(topic_id, workspace)
        final_text = self._selected_final_text(topic_id, workspace)
        scenes = self._selected_scenes(topic_id, workspace)
        scripts = self._selected_scene_scripts(topic_id, workspace, scenes)
        audio_manifest = self.audio.load_manifest(topic_id)
        visual_manifest = self.visuals.load_manifest(topic_id)
        _write_text(root / "script" / "final_script.txt", final_text)
        _write_text(
            root / "script" / "final_script.md",
            _script_markdown(workspace, final_text),
        )
        _write_json(root / "script" / "scenes.json", scenes)
        for script in scripts:
            scene_id = str(script["id"])
            _write_text(
                root / "script" / "scene_scripts" / f"{scene_id}.txt",
                str(script.get("narration") or ""),
            )
            _write_json(
                root / "script" / "scene_scripts" / f"{scene_id}.json",
                script,
            )
        prompt_revisions = self._write_prompts(root, topic_id)
        validation, fact_check, content_quality = self._write_quality(
            root,
            topic_id,
            approved.get("final_script"),
            workspace["final_script"]["summary"].get(
                "approved_content_sha256"
            ),
        )
        self._write_assets(root, topic_id, assets, scenes)
        self._write_audio_assets(root, topic_id, audio_manifest)
        self._write_visual_assets(root, topic_id, visual_manifest)
        self._write_subtitles(root, topic_id, assets, scripts)
        rendered_video = self._write_rendered_video(
            root,
            topic_id,
            approved.get("final_script"),
        )
        self._write_metadata(
            root,
            topic_id,
            workspace,
            assets,
            visual_manifest,
        )
        _write_json(
            root / "project" / "topic.json",
            self.projects.topic_document(topic_id),
        )
        _write_json(
            root / "project" / "effective_config.json",
            self.projects.effective_config(topic_id),
        )
        _write_json(
            root / "project" / "approved_revisions.json",
            approved,
        )
        included_files = sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file()
        )
        hashes = {
            relative: _sha256_file(root / relative)
            for relative in included_files
        }
        provider_metadata = self._provider_metadata(topic_id, approved)
        manifest = {
            "schema_version": 1,
            "export_id": export_id,
            "topic_id": topic_id,
            "created_at": _timestamp(),
            "approved_revision_ids": approved,
            "content_hashes": hashes,
            "prompt_revisions": prompt_revisions,
            "provider_model_metadata": provider_metadata,
            "included_files": included_files,
            "missing_optional_assets": readiness["warnings"],
            "validation_status": (
                validation.get("status") if validation else "NOT_RUN"
            ),
            "fact_check_status": (
                fact_check.get("status") if fact_check else "NOT_RUN"
            ),
            "content_quality_status": (
                content_quality.get("status")
                if content_quality
                else "NOT_RUN"
            ),
            "quality_gate_state": readiness["quality_gate_state"],
            "quality_override": readiness.get("quality_override"),
            "publish_readiness_status": readiness["status"],
            "readiness": readiness,
            "visual_asset_manifest_id": (
                visual_manifest.get("manifest_id")
                if visual_manifest
                else None
            ),
            "audio_manifest_id": (
                audio_manifest.get("manifest_id")
                if audio_manifest
                else None
            ),
            "rendered_video": rendered_video,
        }
        _write_json(root / "manifest.json", manifest)

    def _versioned_audio_ready(
        self,
        topic_id: str,
        manifest: dict[str, Any] | None,
        scene_ids: list[str],
    ) -> bool:
        if not isinstance(manifest, dict):
            return False
        segments = manifest.get("segments")
        if not isinstance(segments, list) or not segments:
            return False
        covered = {
            item.get("scene_id")
            for item in segments
            if isinstance(item, dict)
        }
        if not set(scene_ids) <= covered:
            return False
        try:
            for item in segments:
                revision_id = item.get("audio_revision_id")
                if not isinstance(revision_id, str):
                    return False
                self.audio.load_revision(topic_id, revision_id)
            source = self._audio_manifest_source(topic_id, manifest)
        except (OSError, ValidationError):
            return False
        expected = manifest.get("concatenated_sha256")
        return bool(
            source is not None
            and isinstance(expected, str)
            and _sha256_file(source) == expected
            and isinstance(manifest.get("total_duration_sec"), (int, float))
            and not isinstance(manifest.get("total_duration_sec"), bool)
            and manifest["total_duration_sec"] > 0
        )

    def _current_validated_render(
        self,
        topic_id: str,
        final_script_revision_id: str | None,
    ) -> dict[str, Any] | None:
        if not final_script_revision_id:
            return None
        try:
            workspace = self.renders.workspace(topic_id)
            revision = workspace.get("current_video_revision")
            validation = workspace.get("validation")
            manifest = workspace.get("manifest")
            subtitle_revision_id = workspace.get(
                "current_subtitle_revision_id"
            )
            if not all(
                isinstance(value, dict)
                for value in (revision, validation, manifest)
            ) or not isinstance(subtitle_revision_id, str):
                return None
            video_revision_id = revision.get("video_revision_id")
            manifest_id = revision.get("manifest_id")
            output_sha256 = revision.get("output_sha256")
            if not (
                revision.get("final_script_revision_id")
                == final_script_revision_id
                and revision.get("validation_state") in {"passed", "warning"}
                and validation.get("valid") is True
                and validation.get("status") in {"passed", "warning"}
                and validation.get("video_revision_id") == video_revision_id
                and validation.get("subtitle_revision_id")
                == subtitle_revision_id
                and validation.get("output_sha256") == output_sha256
                and manifest.get("manifest_id") == manifest_id
                and manifest.get("rendered_video_revision_id")
                == video_revision_id
                and manifest.get("subtitle_revision_id")
                == subtitle_revision_id
                and manifest.get("final_script_revision_id")
                == final_script_revision_id
                and manifest.get("plan_sha256")
                == revision.get("plan_sha256")
                and manifest.get("output_sha256") == output_sha256
                and manifest.get("validation_state")
                == revision.get("validation_state")
                and manifest.get("status") == "succeeded"
            ):
                return None
            return {
                "revision": revision,
                "validation": validation,
                "manifest": manifest,
                "subtitle_revision_id": subtitle_revision_id,
                "video_path": self.renders.video_path(
                    topic_id,
                    video_revision_id,
                ),
                "subtitle_path": self.renders.subtitle_path(
                    topic_id,
                    subtitle_revision_id,
                ),
            }
        except (OSError, ValidationError):
            return None

    def _write_rendered_video(
        self,
        root: Path,
        topic_id: str,
        final_script_revision_id: str | None,
    ) -> dict[str, Any] | None:
        current = self._current_validated_render(
            topic_id,
            final_script_revision_id,
        )
        if current is None:
            return None
        revision = current["revision"]
        manifest = current["manifest"]
        validation = current["validation"]
        video_destination = root / "video" / "final_video.mp4"
        subtitle_destination = root / "subtitles" / "final.srt"
        video_destination.parent.mkdir(parents=True, exist_ok=True)
        subtitle_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(current["video_path"], video_destination)
        shutil.copy2(current["subtitle_path"], subtitle_destination)
        _write_json(root / "video" / "render_manifest.json", manifest)
        _write_json(root / "video" / "media_validation.json", validation)
        return {
            "video_revision_id": revision["video_revision_id"],
            "render_manifest_id": manifest["manifest_id"],
            "subtitle_revision_id": current["subtitle_revision_id"],
            "final_script_revision_id": final_script_revision_id,
            "plan_sha256": revision["plan_sha256"],
            "output_sha256": revision["output_sha256"],
            "validation_status": validation["status"],
        }

    def _approved_revisions(
        self,
        topic_id: str,
        workspace: dict[str, Any],
    ) -> dict[str, str]:
        result: dict[str, str] = {}
        for summary in workspace["artifact_summaries"]:
            revision_id = summary["approved_revision_id"]
            if revision_id:
                key = summary["artifact_kind"]
                if summary["artifact_id"] != summary["artifact_kind"]:
                    key = f"{key}:{summary['artifact_id']}"
                result[key] = revision_id
        return result

    def _selected_final_text(
        self,
        topic_id: str,
        workspace: dict[str, Any],
    ) -> str:
        approved = self._approved_final_text(topic_id, workspace)
        if approved is not None:
            return approved
        value = workspace["final_script"]["final_script"]
        if not isinstance(value, str):
            raise ValidationError("final script content must be text")
        return value

    def _approved_final_text(
        self,
        topic_id: str,
        workspace: dict[str, Any],
    ) -> str | None:
        revision_id = workspace["final_script"]["summary"][
            "approved_revision_id"
        ]
        if not revision_id:
            return None
        revision = self.workspace.editor.revision_store.load_revision(
            topic_id,
            ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            revision_id,
        )
        if not isinstance(revision.content, str):
            raise ValidationError(
                "approved final script content must be text"
            )
        return revision.content

    def _selected_scenes(
        self,
        topic_id: str,
        workspace: dict[str, Any],
    ) -> dict[str, Any]:
        summary = workspace["scenes"]["scene_plan_summary"]
        revision_id = summary["approved_revision_id"]
        if revision_id:
            revision = self.workspace.editor.revision_store.load_revision(
                topic_id,
                ArtifactRef(ArtifactKind.SCENE_PLAN),
                revision_id,
            )
            if isinstance(revision.content, dict):
                return dict(revision.content)
        return {
            "topic": topic_id,
            "scenes": [
                scene["scene"]
                for scene in workspace["scenes"]["scenes"]
                if scene["scene"] is not None
            ],
        }

    def _selected_scene_scripts(
        self,
        topic_id: str,
        workspace: dict[str, Any],
        scenes: dict[str, Any],
    ) -> list[dict[str, Any]]:
        by_id = {
            script["scene_id"]: script
            for script in workspace["scene_scripts"]
        }
        result: list[dict[str, Any]] = []
        for scene in scenes.get("scenes", []):
            scene_id = str(scene.get("id") or "")
            item = by_id.get(scene_id)
            if item is None:
                continue
            revision_id = item["summary"]["approved_revision_id"]
            if revision_id:
                revision = self.workspace.editor.revision_store.load_revision(
                    topic_id,
                    ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
                    revision_id,
                )
                if isinstance(revision.content, dict):
                    result.append(dict(revision.content))
                    continue
            if isinstance(item["scene_script"], dict):
                result.append(dict(item["scene_script"]))
        return result

    def _write_prompts(self, root: Path, topic_id: str) -> dict[str, str]:
        revisions: dict[str, str] = {}
        payload: dict[str, Any] = {}
        for stage in (
            PromptStage.OUTLINE,
            PromptStage.SCENE_PLAN,
            PromptStage.SCENE_SCRIPT,
        ):
            prompt = self.workspace.prompt_service.get_active_template(
                topic_id,
                stage,
            )
            revisions[stage.value] = prompt.prompt_revision_id
            payload[stage.value] = prompt.to_dict()
        _write_json(
            root / "prompts" / "active_prompt_revisions.json",
            payload,
        )
        rendered_root = (
            self.output_dir
            / topic_id
            / "text_factory"
            / "prompts"
            / "rendered"
        )
        destination = root / "prompts" / "rendered_prompts"
        destination.mkdir(parents=True, exist_ok=True)
        if rendered_root.is_dir():
            shutil.copytree(rendered_root, destination, dirs_exist_ok=True)
        return revisions

    def _write_quality(
        self,
        root: Path,
        topic_id: str,
        final_revision_id: str | None,
        content_sha256: str | None,
    ) -> tuple[
        dict[str, Any] | None,
        dict[str, Any] | None,
        dict[str, Any] | None,
    ]:
        artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        validation = _latest_matching(
            self.reports.list_validation(topic_id, artifact_ref),
            final_revision_id,
            content_sha256,
        )
        fact_check = _latest_matching(
            self.reports.list_fact_checks(topic_id, artifact_ref),
            final_revision_id,
            content_sha256,
        )
        content_quality = _latest_matching(
            self.reports.list_content_quality(topic_id, artifact_ref),
            final_revision_id,
            content_sha256,
        )
        _write_json(
            root / "quality" / "validation_report.json",
            validation.to_dict() if validation else {"available": False},
        )
        _write_json(
            root / "quality" / "fact_check_report.json",
            fact_check.to_dict() if fact_check else {"available": False},
        )
        _write_json(
            root / "quality" / "content_quality_report.json",
            (
                content_quality.to_dict()
                if content_quality
                else {"available": False}
            ),
        )
        return (
            validation.to_dict() if validation else None,
            fact_check.to_dict() if fact_check else None,
            content_quality.to_dict() if content_quality else None,
        )

    def _write_assets(
        self,
        root: Path,
        topic_id: str,
        listing: dict[str, Any],
        scenes: dict[str, Any],
    ) -> None:
        (root / "audio" / "imported").mkdir(parents=True, exist_ok=True)
        (root / "visuals" / "imported").mkdir(parents=True, exist_ok=True)
        _write_text(
            root / "audio" / "README.txt",
            "Imported voiceover and scene audio for the editor.\n",
        )
        _write_text(
            root / "visuals" / "README.txt",
            "Imported scene visuals and thumbnail for the editor.\n",
        )
        scene_manifest = {
            str(scene.get("id")): {"visuals": [], "audio": []}
            for scene in scenes.get("scenes", [])
            if isinstance(scene, dict) and scene.get("id")
        }
        for asset in listing["assets"]:
            if asset["kind"] == "subtitle":
                continue
            source = self.assets.asset_path(topic_id, asset)
            if asset["kind"] in {
                "scene_audio",
                "final_voiceover",
                "background_music",
            }:
                directory = root / "audio" / "imported"
            else:
                directory = root / "visuals" / "imported"
            destination = directory / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            scene_id = asset.get("scene_id")
            if scene_id in scene_manifest:
                key = (
                    "audio"
                    if asset["kind"] == "scene_audio"
                    else "visuals"
                )
                scene_manifest[scene_id][key].append(
                    destination.relative_to(root).as_posix()
                )
        _write_json(
            root / "visuals" / "scene_manifest.json",
            scene_manifest,
        )

    def _write_audio_assets(
        self,
        root: Path,
        topic_id: str,
        manifest: dict[str, Any] | None,
    ) -> None:
        destination_manifest = root / "audio" / "audio_manifest.json"
        if manifest is None:
            _write_json(destination_manifest, {"available": False})
            return
        exported_segments: list[dict[str, Any]] = []
        for item in manifest.get("segments", []):
            if not isinstance(item, dict):
                raise ValidationError("audio manifest contains an invalid segment")
            revision_id = item.get("audio_revision_id")
            if not isinstance(revision_id, str):
                raise ValidationError("audio manifest revision ID is invalid")
            revision = self.audio.load_revision(topic_id, revision_id)
            source = self.audio.audio_path(topic_id, revision)
            destination = (
                root
                / "audio"
                / "scenes"
                / revision.scene_id
                / f"{revision.audio_revision_id}{source.suffix.lower()}"
            )
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            exported_segments.append(
                {
                    **item,
                    "exported_path": destination.relative_to(root).as_posix(),
                    "audio_sha256": revision.audio_sha256,
                }
            )
        concatenated = self._audio_manifest_source(topic_id, manifest)
        exported_concatenated: str | None = None
        if concatenated is not None:
            expected = manifest.get("concatenated_sha256")
            if not isinstance(expected, str) or _sha256_file(concatenated) != expected:
                raise ValidationError("concatenated audio checksum mismatch")
            destination = root / "audio" / f"final_audio{concatenated.suffix.lower()}"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(concatenated, destination)
            exported_concatenated = destination.relative_to(root).as_posix()
        _write_json(
            destination_manifest,
            {
                **manifest,
                "segments": exported_segments,
                "exported_concatenated_path": exported_concatenated,
            },
        )

    def _audio_manifest_source(
        self,
        topic_id: str,
        manifest: dict[str, Any],
    ) -> Path | None:
        relative = manifest.get("concatenated_path")
        if relative is None:
            return None
        if not isinstance(relative, str) or not relative.strip():
            raise ValidationError("audio manifest concatenated path is invalid")
        topic_root = ensure_within_root(
            self.output_dir / topic_id,
            self.output_dir,
        )
        audio_root = ensure_within_root(
            topic_root / "text_factory" / "audio",
            topic_root,
        )
        source = ensure_within_root(audio_root / relative, audio_root)
        if not source.is_file() or source.stat().st_size <= 0:
            raise ValidationError("concatenated audio file is missing")
        return source

    def _write_visual_assets(
        self,
        root: Path,
        topic_id: str,
        manifest: dict[str, Any] | None,
    ) -> None:
        if manifest is None:
            _write_json(
                root / "visuals" / "visual_asset_manifest.json",
                {"available": False},
            )
            return
        exported_assets: list[dict[str, Any]] = []
        for item in manifest.get("assets", []):
            if not isinstance(item, dict):
                continue
            revision_id = item.get("asset_revision_id")
            if not isinstance(revision_id, str):
                continue
            revision = self.visuals.load_asset(topic_id, revision_id)
            source = self.visuals.asset_path(topic_id, revision)
            preview = self.visuals.asset_preview_path(topic_id, revision)
            directory = (
                root
                / "visuals"
                / "scenes"
                / revision.scene_id
                / revision.slot_kind
            )
            destination = directory / f"original{source.suffix.lower()}"
            preview_destination = directory / "preview.png"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            shutil.copy2(preview, preview_destination)
            exported_assets.append(
                {
                    **revision.to_dict(),
                    "exported_path": destination.relative_to(root).as_posix(),
                    "exported_preview_path": preview_destination.relative_to(
                        root
                    ).as_posix(),
                }
            )
        thumbnail_id = manifest.get("thumbnail_revision_id")
        exported_thumbnail: dict[str, Any] | None = None
        if isinstance(thumbnail_id, str):
            revision = self.visuals.load_thumbnail(topic_id, thumbnail_id)
            source = self.visuals.thumbnail_path(topic_id, revision)
            preview = self.visuals.thumbnail_preview_path(topic_id, revision)
            destination = root / "visuals" / "thumbnail" / (
                f"thumbnail{source.suffix.lower()}"
            )
            preview_destination = root / "visuals" / "thumbnail" / "preview.png"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            shutil.copy2(preview, preview_destination)
            exported_thumbnail = {
                **revision.to_dict(),
                "exported_path": destination.relative_to(root).as_posix(),
                "exported_preview_path": preview_destination.relative_to(
                    root
                ).as_posix(),
            }
        _write_json(
            root / "visuals" / "visual_asset_manifest.json",
            {
                **manifest,
                "assets": exported_assets,
                "thumbnail": exported_thumbnail,
            },
        )
        _write_json(
            root / "visuals" / "licenses.json",
            {
                "assets": [
                    {
                        "asset_revision_id": item["asset_revision_id"],
                        "scene_id": item["scene_id"],
                        "slot_kind": item["slot_kind"],
                        "license": item["license"],
                    }
                    for item in exported_assets
                ],
                "thumbnail": (
                    {
                        "thumbnail_revision_id": exported_thumbnail[
                            "thumbnail_revision_id"
                        ],
                        "license": exported_thumbnail["license"],
                    }
                    if exported_thumbnail
                    else None
                ),
            },
        )

    def _write_subtitles(
        self,
        root: Path,
        topic_id: str,
        listing: dict[str, Any],
        scripts: list[dict[str, Any]],
    ) -> None:
        subtitle = next(
            (
                asset
                for asset in listing["assets"]
                if asset["kind"] == "subtitle"
            ),
            None,
        )
        if subtitle is not None:
            source = self.assets.asset_path(topic_id, subtitle)
            text = source.read_text(encoding="utf-8-sig")
            if source.suffix.lower() == ".vtt":
                text = _vtt_to_srt(text)
            _write_text(root / "subtitles" / "subtitles.srt", text)
            return
        segments = _subtitle_segments(scripts)
        _write_json(
            root / "subtitles" / "subtitle_segments.json",
            {"segments": segments},
        )
        _write_text(
            root / "subtitles" / "subtitles_template.srt",
            _segments_to_srt(segments),
        )

    def _write_metadata(
        self,
        root: Path,
        topic_id: str,
        workspace: dict[str, Any],
        listing: dict[str, Any],
        visual_manifest: dict[str, Any] | None,
    ) -> None:
        youtube = dict(listing["youtube_metadata"])
        youtube.setdefault("title", workspace["topic_metadata"]["title"])
        legacy_thumbnail = next(
            (
                f"../visuals/imported/{Path(asset['stored_path']).name}"
                for asset in listing["assets"]
                if asset["kind"] == "thumbnail"
            ),
            None,
        )
        youtube["thumbnail"] = (
            "../visuals/thumbnail/thumbnail"
            + self.visuals.thumbnail_path(
                topic_id,
                self.visuals.load_thumbnail(
                    topic_id,
                    visual_manifest["thumbnail_revision_id"],
                ),
            ).suffix.lower()
            if visual_manifest
            and isinstance(visual_manifest.get("thumbnail_revision_id"), str)
            else legacy_thumbnail
        )
        _write_json(
            root / "metadata" / "youtube_metadata.json",
            youtube,
        )
        source_files = []
        for filename in ("context.txt", "facts.yaml", "sources.yaml"):
            path = self.data_dir / topic_id / filename
            if path.is_file():
                source_files.append(
                    {
                        "name": filename,
                        "content_sha256": _sha256_file(path),
                    }
                )
        _write_json(
            root / "metadata" / "sources.json",
            {"local_sources": source_files},
        )
        music = listing.get("background_music") or {}
        credits = [
            "Created with ToYouGen.",
            f"Topic: {workspace['topic_metadata']['title']}",
        ]
        if any(music.values()):
            credits.append(
                "Music: "
                + " - ".join(
                    value
                    for value in (
                        music.get("artist"),
                        music.get("title"),
                        music.get("license"),
                    )
                    if value
                )
            )
        _write_text(
            root / "metadata" / "credits.txt",
            "\n".join(credits) + "\n",
        )

    def _provider_metadata(
        self,
        topic_id: str,
        approved: dict[str, str],
    ) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for artifact_id, revision_id in approved.items():
            kind = _kind_from_artifact_id(artifact_id)
            item_id = (
                artifact_id.split(":", 1)[1]
                if ":" in artifact_id
                else None
            )
            try:
                revision = self.workspace.editor.revision_store.load_revision(
                    topic_id,
                    ArtifactRef(kind, item_id),
                    revision_id,
                )
            except (FileNotFoundError, ValidationError, ValueError):
                continue
            records.append(
                {
                    "artifact_id": artifact_id,
                    "revision_id": revision_id,
                    "provider": revision.provider,
                    "model": revision.model,
                }
            )
        return records


def _quality_blocker(
    code: str,
    message: str,
    remediation: str,
    revision_id: str | None,
    *,
    severity: str = "error",
) -> ReadinessBlocker:
    return ReadinessBlocker(
        code=code,
        stage="quality",
        severity=severity,
        message=message,
        remediation=remediation,
        artifact_kind="final_script",
        artifact_id="final_script",
        revision_id=revision_id,
    )


def _check_blockers(
    checks: list[dict[str, Any]],
    *,
    revision_id: str | None,
) -> list[ReadinessBlocker]:
    quality_keys = {
        "script.validation",
        "script.fact_check",
        "script.content_quality",
    }
    blockers: list[ReadinessBlocker] = []
    for check in checks:
        if check["key"] in quality_keys or check["status"] == "READY":
            continue
        category = str(check["category"])
        artifact_kind = {
            "Audio": "audio",
            "Visuals": "visual",
            "Video": "video",
            "Subtitles": "subtitle",
            "Metadata": "metadata",
        }.get(category, "final_script")
        code = "READINESS_" + re.sub(
            r"[^A-Za-z0-9]+",
            "_",
            str(check["key"]),
        ).strip("_").upper()
        blockers.append(
            ReadinessBlocker(
                code=code,
                stage=category.casefold(),
                severity="error" if check["required"] else "warning",
                message=f"Readiness check did not pass: {check['label']}.",
                remediation=f"Complete the {check['label'].casefold()} check.",
                artifact_kind=artifact_kind,
                artifact_id=str(check["key"]),
                revision_id=revision_id,
            )
        )
    return blockers


def _readiness_checks(
    workspace: dict[str, Any],
    listing: dict[str, Any],
    *,
    approved_final_text: str,
    scene_ids: list[str],
    versioned_audio_ready: bool = False,
    visual_manifest: dict[str, Any] | None = None,
    rendered_video_ready: bool = False,
    rendered_duration_ready: bool = False,
) -> list[dict[str, Any]]:
    final = workspace["final_script"]
    validation = workspace["validation_summary"]
    fact = workspace["fact_check_summary"]
    assets = listing["assets"]
    audio_assets = [
        asset
        for asset in assets
        if asset["kind"] in {"scene_audio", "final_voiceover"}
    ]
    visuals = {
        asset.get("scene_id")
        for asset in assets
        if asset["kind"] == "scene_image"
    }
    versioned_visual_ready = bool(
        visual_manifest
        and visual_manifest.get("coverage_ready") is True
        and {
            item.get("scene_id")
            for item in visual_manifest.get("assets", [])
            if isinstance(item, dict) and item.get("slot_kind") == "primary"
        }
        >= set(scene_ids)
    )
    youtube = listing["youtube_metadata"]
    checks = [
        _check(
            "script.approved",
            "Script",
            "Approved final script",
            bool(final["summary"]["approved_revision_id"]),
            required=True,
        ),
        _check(
            "script.placeholders",
            "Script",
            "No placeholders",
            not bool(_PLACEHOLDER_RE.search(approved_final_text)),
            required=True,
        ),
        _quality_check("script.validation", "Validation passed", validation),
        _quality_check("script.fact_check", "Fact-check passed", fact),
        _check(
            "audio.attached",
            "Audio",
            "Voiceover or scene audio attached",
            versioned_audio_ready or bool(audio_assets),
        ),
        _check(
            "audio.readable",
            "Audio",
            "Attached audio is readable",
            versioned_audio_ready
            or (
                bool(audio_assets)
                and all(asset.get("readable") is True for asset in audio_assets)
            ),
        ),
        _check(
            "audio.duration",
            "Audio",
            "Audio duration is available",
            versioned_audio_ready
            or any(_positive_duration(asset) for asset in audio_assets),
        ),
        _check(
            "visuals.coverage",
            "Visuals",
            "Every active scene has a visual",
            bool(scene_ids)
            and (
                versioned_visual_ready
                or all(scene_id in visuals for scene_id in scene_ids)
            ),
        ),
        _check(
            "render.validated",
            "Video",
            "Validated rendered video matches the approved script",
            rendered_video_ready,
            required=True,
        ),
        _check(
            "render.duration_limit",
            "Video",
            "Rendered duration is within video.max_duration_sec",
            rendered_duration_ready,
            required=True,
        ),
        _check(
            "subtitles.present",
            "Subtitles",
            "Timed subtitle file attached",
            rendered_video_ready
            or any(asset["kind"] == "subtitle" for asset in assets),
        ),
        _check(
            "metadata.title",
            "Metadata",
            "Video title",
            bool(str(youtube.get("title") or "").strip()),
        ),
        _check(
            "metadata.description",
            "Metadata",
            "Video description",
            bool(str(youtube.get("description") or "").strip()),
        ),
        _check(
            "metadata.tags",
            "Metadata",
            "Video tags",
            bool(youtube.get("tags")),
        ),
        _check(
            "metadata.thumbnail",
            "Metadata",
            "Thumbnail attached",
            bool(
                visual_manifest
                and visual_manifest.get("thumbnail_revision_id")
            )
            or any(asset["kind"] == "thumbnail" for asset in assets),
        ),
        _check(
            "metadata.sources",
            "Metadata",
            "Local sources available",
            workspace["context_summary"]["available"],
        ),
    ]
    return checks


def _positive_duration(asset: dict[str, Any]) -> bool:
    media = asset.get("media")
    if not isinstance(media, dict):
        return False
    duration = media.get("duration_sec")
    return (
        not isinstance(duration, bool)
        and isinstance(duration, (int, float))
        and duration > 0
    )


def _render_duration(rendered: dict[str, Any] | None) -> float | None:
    if not isinstance(rendered, dict):
        return None
    revision = rendered.get("revision")
    if not isinstance(revision, dict):
        return None
    value = revision.get("duration_sec")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value > 0 else None


def _check(
    key: str,
    category: str,
    label: str,
    passed: bool,
    *,
    required: bool = False,
) -> dict[str, Any]:
    return {
        "key": key,
        "category": category,
        "label": label,
        "status": "READY" if passed else ("MISSING" if required else "WARNING"),
        "required": required,
    }


def _quality_check(
    key: str,
    label: str,
    summary: dict[str, Any],
) -> dict[str, Any]:
    passed = (
        summary["available"]
        and not summary["stale"]
        and summary["status"] == "passed"
    )
    return _check(key, "Script", label, passed)


def _latest_matching(
    reports: list[Any],
    revision_id: str | None,
    content_sha256: str | None,
) -> Any | None:
    matches = [
        report
        for report in reports
        if report.revision_id == revision_id
        and report.content_sha256 == content_sha256
    ]
    return matches[-1] if matches else None


def _script_markdown(workspace: dict[str, Any], script: str) -> str:
    title = workspace["topic_metadata"]["title"]
    return f"# {title}\n\n{script.strip()}\n"


def _subtitle_segments(
    scripts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    cursor = 0.0
    segments: list[dict[str, Any]] = []
    for script in scripts:
        text = str(script.get("narration") or "").strip()
        duration = script.get("estimated_duration_sec")
        if not isinstance(duration, (int, float)) or duration <= 0:
            duration = max(2.0, len(text.split()) / 2.5)
        segments.append(
            {
                "scene_id": script.get("id"),
                "start_sec": round(cursor, 3),
                "end_sec": round(cursor + float(duration), 3),
                "text": text,
            }
        )
        cursor += float(duration)
    return segments


def _segments_to_srt(segments: list[dict[str, Any]]) -> str:
    blocks = []
    for index, segment in enumerate(segments, start=1):
        blocks.append(
            f"{index}\n"
            f"{_srt_time(segment['start_sec'])} --> "
            f"{_srt_time(segment['end_sec'])}\n"
            f"{segment['text']}\n"
        )
    return "\n".join(blocks)


def _srt_time(seconds: float) -> str:
    value = datetime(2000, 1, 1) + timedelta(seconds=seconds)
    return value.strftime("%H:%M:%S,%f")[:-3]


def _vtt_to_srt(value: str) -> str:
    lines = value.replace("\r\n", "\n").splitlines()
    if lines and lines[0].lstrip("\ufeff") == "WEBVTT":
        lines = lines[1:]
    cue_lines = [
        line.replace(".", ",") if "-->" in line else line
        for line in lines
    ]
    blocks = "\n".join(cue_lines).strip().split("\n\n")
    normalized = []
    for index, block in enumerate(blocks, start=1):
        content = block.strip()
        if "-->" not in content:
            continue
        normalized.append(f"{index}\n{content}")
    return "\n\n".join(normalized) + "\n"


def _kind_from_artifact_id(artifact_id: str) -> ArtifactKind:
    prefix = artifact_id.split(":", 1)[0]
    return ArtifactKind(prefix)


def _new_export_id() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"export_{timestamp}_{uuid4().hex[:8]}"


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValidationError(f"invalid export manifest: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError("export manifest must be an object")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )
