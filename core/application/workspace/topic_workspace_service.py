from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

import yaml

from core.application.prompts.template_service import PromptTemplateService
from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.dtos import (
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
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.topic_loader = topic_loader or get_topic
        self.prompt_service = prompt_service or PromptTemplateService()
        self.editor = editor or ArtifactEditorService(self.output_dir)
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

    def get_workspace(self, topic_id: str) -> TopicWorkspaceDTO:
        topic_id = validate_topic_id(topic_id)
        topic = self.topic_loader(topic_id)
        topic_root = resolve_topic_path(self.data_dir, topic_id)
        output_root = resolve_topic_path(self.output_dir, topic_id)
        outline = self.outline_editor.get_outline(topic_id)
        scenes = self.scene_editor.list_scenes(topic_id)
        scene_scripts = tuple(
            self.scene_script_editor.get_scene_script(
                topic_id,
                scene.scene_id,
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
            validation_summary=_validation_summary(output_root),
            fact_check_summary=_fact_check_summary(output_root),
            generation_status=_generation_status(output_root),
            artifact_summaries=tuple(summaries),
        )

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


def _validation_summary(output_root: Path) -> ValidationSummaryDTO:
    data = _load_optional_json(output_root / "script_validation.json")
    if data is None:
        return ValidationSummaryDTO(available=False)
    return ValidationSummaryDTO(
        available=True,
        valid=_optional_bool(data.get("valid")),
        script_sha256=_optional_string(data.get("script_sha256")),
        char_count=_optional_int(data.get("char_count")),
        word_count=_optional_int(data.get("word_count")),
        line_count=_optional_int(data.get("line_count")),
        timestamp=_optional_string(data.get("timestamp")),
        errors=_string_tuple(data.get("errors")),
        warnings=_string_tuple(data.get("warnings")),
    )


def _fact_check_summary(output_root: Path) -> FactCheckSummaryDTO:
    data = _load_optional_json(output_root / "script_fact_report.json")
    if data is None:
        return FactCheckSummaryDTO(available=False)
    return FactCheckSummaryDTO(
        available=True,
        status=_optional_string(data.get("status")),
        script_sha256=_optional_string(data.get("script_sha256")),
        claims_checked=_optional_int(data.get("claims_checked")),
        supported=_optional_int(data.get("supported")),
        uncertain=_optional_int(data.get("uncertain")),
        contradicted=_optional_int(data.get("contradicted")),
        not_checkable=_optional_int(data.get("not_checkable")),
        warnings=_string_tuple(data.get("warnings")),
        errors=_string_tuple(data.get("errors")),
        limitations=_string_tuple(data.get("limitations")),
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
