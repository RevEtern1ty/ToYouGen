"""Assemble the topic workspace from project data, revisions and approvals."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

import yaml

from core.application.prompts.template_service import PromptTemplateService
from core.application.quality import QualityActionService
from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.dtos import (
    ContentQualitySummaryDTO,
    FactCheckSummaryDTO,
    TopicWorkspaceDTO,
    ValidationSummaryDTO,
)
from core.application.workspace.final_script_editor import (
    FinalScriptEditorService,
)
from core.application.workspace.outline_editor import OutlineEditorService
from core.application.workspace.scene_editor import SceneEditorService
from core.application.workspace.scene_script_editor import (
    SceneScriptEditorService,
)
from core.domain.prompts import PromptStage
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.topic_registry import (
    TopicEntry,
    get_topic,
)
from exceptions.validation import ValidationError


TopicLoader = Callable[[str], TopicEntry]


class TopicWorkspaceService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        topic_loader: TopicLoader | None = None,
        prompt_service: PromptTemplateService | None = None,
        editor: ArtifactEditorService | None = None,
        quality_service: QualityActionService | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.topic_loader = topic_loader or get_topic
        self.prompt_service = prompt_service or PromptTemplateService()
        self.editor = editor or ArtifactEditorService(self.output_dir)
        self.quality_service = quality_service or QualityActionService(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            revision_store=self.editor.revision_store,
        )
        self.outline_editor = OutlineEditorService(
            self.output_dir,
            self.editor,
        )
        self.scene_editor = SceneEditorService(
            self.output_dir,
            self.editor,
        )
        self.scene_script_editor = SceneScriptEditorService(
            self.output_dir,
            self.editor,
            self.scene_editor,
        )
        self.final_script_editor = FinalScriptEditorService(
            self.output_dir,
            self.editor,
            self.scene_editor,
        )

    def get_workspace(
        self,
        topic_id: str,
        *,
        topic: TopicEntry | None = None,
    ) -> TopicWorkspaceDTO:
        topic_id = validate_topic_id(topic_id)
        topic = topic or self.topic_loader(topic_id)
        topic_root = resolve_topic_path(self.data_dir, topic_id)
        output_root = resolve_topic_path(self.output_dir, topic_id)
        outline = self.outline_editor.get_outline(topic_id)
        scenes = self.scene_editor.list_scenes(topic_id)
        scene_scripts = tuple(
            self.scene_script_editor.get_scene_script_for_active_scene(
                topic_id,
                scene,
            )
            for scene in scenes.scenes
        )
        final_script = self.final_script_editor.get_final_script(topic_id)
        summaries = [
            outline.summary,
            scenes.scene_plan_summary,
            *[scene.summary for scene in scenes.scenes],
            *[script.summary for script in scene_scripts],
            final_script.summary,
        ]
        validation_status = self.quality_service.validation_status(
            topic_id,
            self.final_script_editor.artifact_ref,
            revision_id=final_script.summary.approved_revision_id,
            content_sha256=(
                final_script.summary.approved_content_sha256
            ),
        )
        fact_status = self.quality_service.fact_check_status(
            topic_id,
            self.final_script_editor.artifact_ref,
            revision_id=final_script.summary.approved_revision_id,
            content_sha256=(
                final_script.summary.approved_content_sha256
            ),
        )
        content_quality_status = self.quality_service.content_quality_status(
            topic_id,
            self.final_script_editor.artifact_ref,
            revision_id=final_script.summary.approved_revision_id,
            content_sha256=(
                final_script.summary.approved_content_sha256
            ),
        )
        approved_text_sha256 = self._approved_text_sha256(
            topic_id,
            final_script.summary.approved_revision_id,
        )
        return TopicWorkspaceDTO(
            topic_id=topic_id,
            topic_metadata=_topic_metadata(topic),
            topic_status=topic.status,
            context_summary=_context_summary(topic_root),
            prompt_stages=self._prompt_summaries(topic_id),
            outline=outline,
            scenes=scenes,
            scene_scripts=scene_scripts,
            final_script=final_script,
            validation_summary=_validation_summary(
                output_root,
                validation_status,
                approved_text_sha256,
            ),
            fact_check_summary=_fact_check_summary(
                output_root,
                fact_status,
                approved_text_sha256,
            ),
            content_quality_summary=_content_quality_summary(
                content_quality_status,
            ),
            generation_status=_generation_status(output_root),
            artifact_summaries=tuple(summaries),
        )

    def _approved_text_sha256(
        self,
        topic_id: str,
        revision_id: str | None,
    ) -> str | None:
        if revision_id is None:
            return None
        revision = self.editor.revision_store.load_revision(
            topic_id,
            self.final_script_editor.artifact_ref,
            revision_id,
        )
        if not isinstance(revision.content, str):
            return None
        return hashlib.sha256(
            revision.content.encode("utf-8")
        ).hexdigest()

    def _prompt_summaries(
        self,
        topic_id: str,
    ) -> tuple[dict[str, Any], ...]:
        stages = (
            PromptStage.OUTLINE,
            PromptStage.SCENE_PLAN,
            PromptStage.SCENE_SCRIPT,
        )
        summaries: list[dict[str, Any]] = []
        for stage in stages:
            template = self.prompt_service.get_active_template(
                topic_id,
                stage,
            )
            summaries.append(
                {
                    "stage": stage.value,
                    "prompt_revision_id": template.prompt_revision_id,
                    "scope": template.scope.value,
                    "name": template.name,
                    "description": template.description,
                    "content_sha256": template.content_sha256,
                    "variables": sorted(template.variable_schema),
                }
            )
        return tuple(summaries)


def _topic_metadata(topic: TopicEntry) -> dict[str, Any]:
    return {
        key: value
        for key, value in asdict(topic).items()
        if value is not None
    }


def _context_summary(topic_root: Path) -> dict[str, Any]:
    context_path = topic_root / "context.txt"
    context = _read_utf8_text(context_path) if context_path.is_file() else ""
    facts_count = 0
    facts_path = topic_root / "facts.yaml"
    if facts_path.is_file():
        try:
            facts = yaml.safe_load(_read_utf8_text(facts_path))
        except yaml.YAMLError as exc:
            raise ValidationError(f"invalid facts.yaml: {exc}") from exc
        if isinstance(facts, list):
            facts_count = len(facts)
        elif isinstance(facts, dict):
            facts_count = len(facts)
    compact = " ".join(context.split())
    return {
        "available": bool(context.strip()),
        "char_count": len(context),
        "word_count": len(context.split()),
        "line_count": len(context.splitlines()),
        "facts_count": facts_count,
        "excerpt": compact[:280],
        "excerpt_truncated": len(compact) > 280,
    }


def _validation_summary(
    output_root: Path,
    bound_status: dict[str, Any],
    active_content_sha256: str | None,
) -> ValidationSummaryDTO:
    if bound_status.get("available"):
        report = bound_status["report"]
        metrics = report.get("metrics", {})
        return ValidationSummaryDTO(
            available=True,
            status=report.get("status"),
            artifact_kind=report.get("artifact_kind"),
            artifact_id=report.get("artifact_id"),
            revision_id=report.get("revision_id"),
            content_sha256=report.get("content_sha256"),
            validator_version=report.get("validator_version"),
            created_at=report.get("created_at"),
            stale=bool(bound_status.get("stale")),
            stale_reason=bound_status.get("stale_reason"),
            metrics=dict(metrics) if isinstance(metrics, dict) else {},
            valid=report.get("status") == "passed",
            script_sha256=report.get("content_sha256"),
            char_count=_optional_int(metrics.get("char_count")),
            word_count=_optional_int(metrics.get("word_count")),
            line_count=_optional_int(metrics.get("line_count")),
            timestamp=report.get("created_at"),
            errors=_string_tuple(report.get("errors")),
            warnings=_string_tuple(report.get("warnings")),
        )
    data = _load_optional_json(output_root / "script_validation.json")
    if data is None:
        return ValidationSummaryDTO(available=False)
    script_sha256 = _optional_string(data.get("script_sha256"))
    stale = bool(
        active_content_sha256
        and script_sha256 != active_content_sha256
    )
    return ValidationSummaryDTO(
        available=True,
        status="passed" if data.get("valid") is True else "failed",
        content_sha256=script_sha256,
        stale=stale,
        stale_reason=(
            "VALIDATION_OUTDATED" if stale else None
        ),
        valid=_optional_bool(data.get("valid")),
        script_sha256=script_sha256,
        char_count=_optional_int(data.get("char_count")),
        word_count=_optional_int(data.get("word_count")),
        line_count=_optional_int(data.get("line_count")),
        timestamp=_optional_string(data.get("timestamp")),
        errors=_string_tuple(data.get("errors")),
        warnings=_string_tuple(data.get("warnings")),
    )


def _fact_check_summary(
    output_root: Path,
    bound_status: dict[str, Any],
    active_content_sha256: str | None,
) -> FactCheckSummaryDTO:
    if bound_status.get("available"):
        report = bound_status["report"]
        metrics = report.get("metrics", {})
        details = report.get("details", {})
        return FactCheckSummaryDTO(
            available=True,
            artifact_kind=report.get("artifact_kind"),
            artifact_id=report.get("artifact_id"),
            revision_id=report.get("revision_id"),
            content_sha256=report.get("content_sha256"),
            validator_version=report.get("validator_version"),
            created_at=report.get("created_at"),
            stale=bool(bound_status.get("stale")),
            stale_reason=bound_status.get("stale_reason"),
            metrics=dict(metrics) if isinstance(metrics, dict) else {},
            status=report.get("status"),
            script_sha256=report.get("content_sha256"),
            claims_checked=_optional_int(
                metrics.get("claims_checked")
            ),
            supported=_optional_int(metrics.get("supported")),
            insufficient=_optional_int(metrics.get("insufficient")),
            uncertain=_optional_int(
                metrics.get("uncertain", metrics.get("insufficient"))
            ),
            contradicted=_optional_int(metrics.get("contradicted")),
            not_checkable=_optional_int(
                metrics.get("not_checkable")
            ),
            warnings=_string_tuple(report.get("warnings")),
            errors=_string_tuple(report.get("errors")),
            limitations=_string_tuple(details.get("limitations")),
        )
    data = _load_optional_json(output_root / "script_fact_report.json")
    if data is None:
        return FactCheckSummaryDTO(available=False)
    script_sha256 = _optional_string(data.get("script_sha256"))
    stale = bool(
        active_content_sha256
        and script_sha256 != active_content_sha256
    )
    return FactCheckSummaryDTO(
        available=True,
        content_sha256=script_sha256,
        stale=stale,
        stale_reason=(
            "VALIDATION_OUTDATED" if stale else None
        ),
        status=_optional_string(data.get("status")),
        script_sha256=script_sha256,
        claims_checked=_optional_int(data.get("claims_checked")),
        supported=_optional_int(data.get("supported")),
        insufficient=_optional_int(
            data.get("insufficient", data.get("uncertain"))
        ),
        uncertain=_optional_int(data.get("uncertain")),
        contradicted=_optional_int(data.get("contradicted")),
        not_checkable=_optional_int(data.get("not_checkable")),
        warnings=_string_tuple(data.get("warnings")),
        errors=_string_tuple(data.get("errors")),
        limitations=_string_tuple(data.get("limitations")),
    )


def _content_quality_summary(
    bound_status: dict[str, Any],
) -> ContentQualitySummaryDTO:
    if not bound_status.get("available"):
        return ContentQualitySummaryDTO(available=False)
    report = bound_status["report"]
    return ContentQualitySummaryDTO(
        available=True,
        status=_optional_string(report.get("status")),
        artifact_kind=_optional_string(report.get("artifact_kind")),
        artifact_id=_optional_string(report.get("artifact_id")),
        revision_id=_optional_string(report.get("revision_id")),
        content_sha256=_optional_string(report.get("content_sha256")),
        validator_version=_optional_string(report.get("validator_version")),
        created_at=_optional_string(report.get("created_at")),
        stale=bool(bound_status.get("stale")),
        stale_reason=_optional_string(bound_status.get("stale_reason")),
        blockers=_string_tuple(report.get("blockers")),
        warnings=_string_tuple(report.get("warnings")),
        metrics=(
            dict(report["metrics"])
            if isinstance(report.get("metrics"), dict)
            else {}
        ),
        recommendations=_string_tuple(report.get("recommendations")),
        evidence=_mapping_tuple(report.get("evidence")),
        unresolved_claims=_mapping_tuple(
            report.get("unresolved_claims")
        ),
        editorial_rubric=(
            dict(report["editorial_rubric"])
            if isinstance(report.get("editorial_rubric"), dict)
            else {}
        ),
        source_anchors=_mapping_tuple(report.get("source_anchors")),
        editorial_review=(
            dict(bound_status["editorial_review"])
            if isinstance(bound_status.get("editorial_review"), dict)
            else {}
        ),
    )


def _generation_status(output_root: Path) -> dict[str, Any]:
    data = _load_optional_json(output_root / "pipeline_result.json")
    if data is None:
        return {"available": False}
    result: dict[str, Any] = {"available": True}
    for key in (
        "success",
        "mode",
        "product",
        "text_provider",
        "started_at",
        "finished_at",
    ):
        value = data.get(key)
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[key] = value
    steps = data.get("steps")
    if isinstance(steps, list):
        result["steps"] = [
            {
                key: step[key]
                for key in ("name", "status", "message")
                if key in step
                and isinstance(step[key], (str, int, float, bool))
            }
            for step in steps
            if isinstance(step, dict)
        ]
    return result


def _load_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(_read_utf8_text(path))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"invalid {path.name}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ValidationError(f"invalid {path.name}: root must be an object")
    return value


def _read_utf8_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"cannot read {path.name}: {exc}") from exc


def _optional_string(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _optional_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _string_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _mapping_tuple(value: Any) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(dict(item) for item in value if isinstance(item, dict))
