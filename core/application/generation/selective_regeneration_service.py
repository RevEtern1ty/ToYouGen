"""Run a requested generation stage while retaining unaffected revisions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import yaml

from core.application.artifacts.dependency_service import (
    ArtifactDependencyService,
    DependencyImpact,
    LogicalDependencyTarget,
)
from core.application.artifacts.generated_revision_service import (
    GeneratedArtifactRecorder,
)
from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
)
from core.domain.prompts import PromptStage
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.production.content.assemble_script import _assemble_script
from core.production.content.generate_outline import (
    _format_facts,
    _generation_revision_context,
)
from core.production.content.text_generation import (
    OutlineDocument,
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
    StructuredTextGenerationService,
    validate_assembled_script,
    validate_scene_script_against_plan,
    validate_scenes,
)
from exceptions.validation import ValidationError


class OperationControl(Protocol):
    def checkpoint(self, stage: str, progress: int) -> None:
        ...

    def record_revision(self, revision_id: str) -> None:
        ...


class NullOperationControl:
    def checkpoint(self, stage: str, progress: int) -> None:
        del stage, progress

    def record_revision(self, revision_id: str) -> None:
        del revision_id


@dataclass(frozen=True)
class SelectiveRegenerationResult:
    topic_id: str
    operation: str
    target: ArtifactRef
    revisions: tuple[ArtifactRevision, ...]
    input_revisions: dict[str, str]
    prompt_revision_id: str | None
    provider: str | None
    model: str | None
    draft_preserved: bool
    approval_unchanged: bool
    downstream_impacts: tuple[DependencyImpact, ...]
    derived_downstream: tuple[LogicalDependencyTarget, ...]

    @property
    def revision_ids(self) -> tuple[str, ...]:
        return tuple(
            revision.revision_id for revision in self.revisions
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "operation": self.operation,
            "target": self.target.to_dict(),
            "revisions": [
                {
                    "revision_id": revision.revision_id,
                    "content_sha256": revision.content_sha256,
                    "source": revision.source.value,
                    "status": revision.status.value,
                    "prompt_revision_id": revision.prompt_revision_id,
                    "generation_run_id": revision.generation_run_id,
                    "provider": revision.provider,
                    "model": revision.model,
                    "metadata": dict(revision.metadata),
                }
                for revision in self.revisions
            ],
            "input_revisions": dict(self.input_revisions),
            "prompt_revision_id": self.prompt_revision_id,
            "provider": self.provider,
            "model": self.model,
            "draft_preserved": self.draft_preserved,
            "approval_unchanged": self.approval_unchanged,
            "downstream_impacts": [
                impact.to_dict()
                for impact in self.downstream_impacts
            ],
            "derived_downstream": [
                target.value for target in self.derived_downstream
            ],
        }


class SelectiveRegenerationService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
        dependency_service: ArtifactDependencyService | None = None,
        generation_service_factory=None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.editor = editor or ArtifactEditorService(self.output_dir)
        self.dependencies = (
            dependency_service
            or ArtifactDependencyService(self.output_dir)
        )
        self.generation_service_factory = (
            generation_service_factory
            or StructuredTextGenerationService
        )
        self.recorder = GeneratedArtifactRecorder(
            self.output_dir,
            self.editor.revision_store,
        )

    def regenerate_outline(
        self,
        topic_id: str,
        prompt_revision_id: str | None = None,
        *,
        mock: bool = False,
        generation_run_id: str | None = None,
        control: OperationControl | None = None,
    ) -> SelectiveRegenerationResult:
        topic_id = validate_topic_id(topic_id)
        target = ArtifactRef(ArtifactKind.OUTLINE)
        operation = "regenerate_outline"
        control = control or NullOperationControl()
        snapshot = self._snapshot(topic_id, target)
        control.checkpoint("resolve_inputs", 5)
        service = self._generation_service(
            topic_id,
            mock=mock,
            generation_run_id=generation_run_id,
            prompt_stage=PromptStage.OUTLINE,
            prompt_revision_id=prompt_revision_id,
        )
        control.checkpoint("provider_generation", 20)
        content = service.generate_outline(
            topic=topic_id,
            context_text=self._context(topic_id),
            facts_text=self._facts(topic_id),
            persist_selected=False,
        )
        control.checkpoint("persist_revision", 75)
        revision = self._record(
            topic_id,
            target,
            content,
            operation=operation,
            service=service,
            input_revisions={},
        )
        control.record_revision(revision.revision_id)
        control.checkpoint("calculate_stale_state", 90)
        return self._result(
            topic_id,
            operation,
            target,
            (revision,),
            {},
            snapshot,
        )

    def regenerate_scene(
        self,
        topic_id: str,
        scene_id: str,
        prompt_revision_id: str | None = None,
        *,
        mock: bool = False,
        generation_run_id: str | None = None,
        control: OperationControl | None = None,
    ) -> SelectiveRegenerationResult:
        topic_id = validate_topic_id(topic_id)
        target = _artifact_ref(ArtifactKind.SCENE, scene_id)
        operation = "regenerate_scene"
        control = control or NullOperationControl()
        snapshot = self._snapshot(topic_id, target)
        control.checkpoint("resolve_approved_inputs", 5)
        outline = self._approved_revision(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
        )
        current_scene = self._approved_revision(topic_id, target)
        current = _scene_plan(current_scene.content)
        service = self._generation_service(
            topic_id,
            mock=mock,
            generation_run_id=generation_run_id,
            prompt_stage=PromptStage.SCENE_PLAN,
            prompt_revision_id=prompt_revision_id,
        )
        control.checkpoint("provider_generation", 20)
        generated = service.generate_scene_plan(
            topic=topic_id,
            outline_json=_mapping(outline.content, "outline"),
            context_text=self._context(topic_id),
            facts_text=self._facts(topic_id),
            persist_selected=False,
        )
        content = _select_scene_candidate(
            generated,
            current,
            outline,
        )
        inputs = {
            "outline": outline.revision_id,
            target.artifact_id: current_scene.revision_id,
        }
        control.checkpoint("persist_revision", 75)
        revision = self._record(
            topic_id,
            target,
            content,
            operation=operation,
            service=service,
            input_revisions=inputs,
        )
        control.record_revision(revision.revision_id)
        control.checkpoint("calculate_stale_state", 90)
        return self._result(
            topic_id,
            operation,
            target,
            (revision,),
            inputs,
            snapshot,
        )

    def generate_scene_plan(
        self,
        topic_id: str,
        prompt_revision_id: str | None = None,
        *,
        mock: bool = False,
        generation_run_id: str | None = None,
        control: OperationControl | None = None,
    ) -> SelectiveRegenerationResult:
        topic_id = validate_topic_id(topic_id)
        target = ArtifactRef(ArtifactKind.SCENE_PLAN)
        operation = "generate_scene_plan"
        control = control or NullOperationControl()
        snapshot = self._snapshot(topic_id, target)
        control.checkpoint("resolve_approved_inputs", 5)
        outline = self._approved_revision(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
        )
        service = self._generation_service(
            topic_id,
            mock=mock,
            generation_run_id=generation_run_id,
            prompt_stage=PromptStage.SCENE_PLAN,
            prompt_revision_id=prompt_revision_id,
        )
        control.checkpoint("provider_generation", 20)
        content = service.generate_scene_plan(
            topic=topic_id,
            outline_json=_mapping(outline.content, "outline"),
            context_text=self._context(topic_id),
            facts_text=self._facts(topic_id),
            persist_selected=False,
        )
        validate_scenes(
            ScenesDocument.from_dict(content),
            expected_topic=topic_id,
        )
        inputs = {"outline": outline.revision_id}
        control.checkpoint("persist_revision", 70)
        revisions = [
            self._record(
                topic_id,
                target,
                content,
                operation=operation,
                service=service,
                input_revisions=inputs,
            )
        ]
        control.record_revision(revisions[0].revision_id)
        for raw_scene in content["scenes"]:
            scene_id = str(raw_scene["id"])
            revision = self._record(
                topic_id,
                _artifact_ref(ArtifactKind.SCENE, scene_id),
                raw_scene,
                operation=operation,
                service=service,
                input_revisions=inputs,
            )
            revisions.append(revision)
            control.record_revision(revision.revision_id)
        control.checkpoint("calculate_stale_state", 90)
        return self._result(
            topic_id,
            operation,
            target,
            tuple(revisions),
            inputs,
            snapshot,
        )

    def regenerate_scene_script(
        self,
        topic_id: str,
        scene_id: str,
        prompt_revision_id: str | None = None,
        *,
        mock: bool = False,
        generation_run_id: str | None = None,
        control: OperationControl | None = None,
    ) -> SelectiveRegenerationResult:
        topic_id = validate_topic_id(topic_id)
        target = _artifact_ref(ArtifactKind.SCENE_SCRIPT, scene_id)
        operation = "regenerate_scene_script"
        control = control or NullOperationControl()
        snapshot = self._snapshot(topic_id, target)
        control.checkpoint("resolve_approved_inputs", 5)
        outline = self._approved_revision(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
        )
        scene_ref = _artifact_ref(ArtifactKind.SCENE, scene_id)
        scene = self._approved_revision(topic_id, scene_ref)
        service = self._generation_service(
            topic_id,
            mock=mock,
            generation_run_id=generation_run_id,
            prompt_stage=PromptStage.SCENE_SCRIPT,
            prompt_revision_id=prompt_revision_id,
        )
        control.checkpoint("provider_generation", 20)
        content = service.generate_scene_script(
            topic=topic_id,
            outline_json=_mapping(outline.content, "outline"),
            scene_json=_mapping(scene.content, "scene"),
            facts_text=self._facts(topic_id),
        )
        inputs = {
            "outline": outline.revision_id,
            scene_ref.artifact_id: scene.revision_id,
        }
        control.checkpoint("persist_revision", 75)
        revision = self._record(
            topic_id,
            target,
            content,
            operation=operation,
            service=service,
            input_revisions=inputs,
        )
        control.record_revision(revision.revision_id)
        control.checkpoint("calculate_stale_state", 90)
        return self._result(
            topic_id,
            operation,
            target,
            (revision,),
            inputs,
            snapshot,
        )

    def assemble_final_script(
        self,
        topic_id: str,
        *,
        generation_run_id: str | None = None,
        control: OperationControl | None = None,
    ) -> SelectiveRegenerationResult:
        topic_id = validate_topic_id(topic_id)
        target = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        operation = "assemble_final_script"
        control = control or NullOperationControl()
        snapshot = self._snapshot(topic_id, target)
        control.checkpoint("resolve_approved_inputs", 5)
        outline = self._approved_revision(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
        )
        plan = self._approved_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENE_PLAN),
        )
        plan_content = _mapping(plan.content, "scene plan")
        raw_scenes = plan_content.get("scenes")
        if not isinstance(raw_scenes, list) or not raw_scenes:
            raise ValidationError(
                "approved scene plan must contain scenes"
            )
        scripts: list[SceneScript] = []
        inputs = {
            "outline": outline.revision_id,
            "scene_plan": plan.revision_id,
        }
        for raw_scene in raw_scenes:
            if not isinstance(raw_scene, dict):
                raise ValidationError(
                    "approved scene plan entries must be objects"
                )
            scene_id = str(raw_scene.get("id") or "")
            scene_revision = self._approved_revision(
                topic_id,
                _artifact_ref(ArtifactKind.SCENE, scene_id),
            )
            script_revision = self._approved_revision(
                topic_id,
                _artifact_ref(
                    ArtifactKind.SCENE_SCRIPT,
                    scene_id,
                ),
            )
            scene = _scene_plan(scene_revision.content)
            script = _scene_script(script_revision.content)
            validate_scene_script_against_plan(script, scene)
            scripts.append(script)
            inputs[f"scene:{scene_id}"] = scene_revision.revision_id
            inputs[f"scene_script:{scene_id}"] = (
                script_revision.revision_id
            )
        control.checkpoint("assemble", 55)
        outline_document = OutlineDocument.from_dict(
            _mapping(outline.content, "outline")
        )
        text = _assemble_script(
            title=outline_document.title,
            scene_scripts=SceneScriptsDocument(
                topic=topic_id,
                scenes=scripts,
            ),
        )
        validate_assembled_script(text)
        control.checkpoint("persist_revision", 75)
        revision = self.editor.revision_service.create_generated_revision(
            topic_id,
            target,
            text,
            generation_run_id=generation_run_id,
            provider="workspace_assembly",
            metadata={
                "operation": operation,
                "input_revisions": inputs,
                "preserved_existing_draft": snapshot.draft_hash is not None,
            },
        )
        self.editor.draft_service.refresh_stale_state(topic_id, target)
        control.record_revision(revision.revision_id)
        control.checkpoint("calculate_stale_state", 90)
        return self._result(
            topic_id,
            operation,
            target,
            (revision,),
            inputs,
            snapshot,
        )

    def _generation_service(
        self,
        topic_id: str,
        *,
        mock: bool,
        generation_run_id: str | None,
        prompt_stage: PromptStage,
        prompt_revision_id: str | None,
    ) -> StructuredTextGenerationService:
        topic_dir = resolve_topic_path(self.data_dir, topic_id)
        config = load_generation_config(topic_dir)
        overrides = (
            {prompt_stage: prompt_revision_id}
            if prompt_revision_id is not None
            else None
        )
        return self.generation_service_factory(
            mock=mock,
            config=config,
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            generation_run_id=generation_run_id,
            prompt_revision_ids=overrides,
        )

    def _record(
        self,
        topic_id: str,
        target: ArtifactRef,
        content: Any,
        *,
        operation: str,
        service: StructuredTextGenerationService,
        input_revisions: dict[str, str],
    ) -> ArtifactRevision:
        metadata = {
            "operation": operation,
            "input_revisions": dict(input_revisions),
            "rendered_prompt_id": (
                service.last_rendered_prompt.rendered_prompt_id
                if service.last_rendered_prompt is not None
                else None
            ),
        }
        return self.recorder.record_generated(
            topic_id,
            target,
            content,
            legacy_path=f"selective:{target.artifact_id}",
            metadata=metadata,
            **_generation_revision_context({}, service, service.mock),
        )

    def _approved_revision(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactRevision:
        path = self.editor.approval_store.approval_path(
            topic_id,
            artifact_ref,
        )
        if not path.exists():
            raise ValidationError(
                "approved parent artifact is required: "
                f"{artifact_ref.artifact_id}"
            )
        approval = self.editor.approval_store.load_approval(
            topic_id,
            artifact_ref,
        )
        if approval.metadata.get("is_stale"):
            raise ValidationError(
                "approved parent artifact is stale: "
                f"{artifact_ref.artifact_id}"
            )
        return self.editor.revision_store.load_revision(
            topic_id,
            artifact_ref,
            approval.approved_revision_id,
        )

    def _context(self, topic_id: str) -> str:
        path = resolve_topic_path(self.data_dir, topic_id) / "context.txt"
        if not path.is_file():
            raise ValidationError("topic context.txt is required")
        try:
            value = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as exc:
            raise ValidationError(
                f"cannot read topic context: {exc}"
            ) from exc
        if not value:
            raise ValidationError("topic context.txt must not be empty")
        return value

    def _facts(self, topic_id: str) -> str:
        path = resolve_topic_path(
            self.output_dir,
            topic_id,
        ) / "facts.yaml"
        if not path.is_file():
            return ""
        try:
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"cannot read facts.yaml: {exc}") from exc
        return _format_facts(value)

    def _result(
        self,
        topic_id: str,
        operation: str,
        target: ArtifactRef,
        revisions: tuple[ArtifactRevision, ...],
        inputs: dict[str, str],
        snapshot: "_TargetSnapshot",
    ) -> SelectiveRegenerationResult:
        current = self._snapshot(topic_id, target)
        revision = revisions[-1]
        return SelectiveRegenerationResult(
            topic_id=topic_id,
            operation=operation,
            target=target,
            revisions=revisions,
            input_revisions=inputs,
            prompt_revision_id=revision.prompt_revision_id,
            provider=revision.provider,
            model=revision.model,
            draft_preserved=(
                snapshot.draft_hash == current.draft_hash
            ),
            approval_unchanged=(
                snapshot.approval_revision_id
                == current.approval_revision_id
            ),
            downstream_impacts=tuple(
                self.dependencies.calculate_impacts(
                    topic_id,
                    target,
                    revision.revision_id,
                )
            ),
            derived_downstream=(
                self.dependencies.downstream_logical_targets(target)
            ),
        )

    def _snapshot(
        self,
        topic_id: str,
        target: ArtifactRef,
    ) -> "_TargetSnapshot":
        draft_path = self.editor.draft_store.current_draft_path(
            topic_id,
            target,
        )
        approval_path = self.editor.approval_store.approval_path(
            topic_id,
            target,
        )
        draft_hash = (
            self.editor.draft_store.load_current_draft(
                topic_id,
                target,
            ).current_content_sha256
            if draft_path.exists()
            else None
        )
        approval_revision_id = (
            self.editor.approval_store.load_approval(
                topic_id,
                target,
            ).approved_revision_id
            if approval_path.exists()
            else None
        )
        return _TargetSnapshot(
            draft_hash=draft_hash,
            approval_revision_id=approval_revision_id,
        )


@dataclass(frozen=True)
class _TargetSnapshot:
    draft_hash: str | None
    approval_revision_id: str | None


def _artifact_ref(
    kind: ArtifactKind,
    item_id: str,
) -> ArtifactRef:
    try:
        return ArtifactRef(kind, item_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc


def _mapping(content: Any, label: str) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError(f"{label} content must be an object")
    return dict(content)


def _scene_plan(content: Any) -> ScenePlan:
    try:
        return ScenePlan.from_dict(_mapping(content, "scene"))
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"invalid scene content: {exc}") from exc


def _scene_script(content: Any) -> SceneScript:
    try:
        return SceneScript.from_dict(
            _mapping(content, "scene script")
        )
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"invalid scene script content: {exc}"
        ) from exc


def _select_scene_candidate(
    document: dict[str, Any],
    current: ScenePlan,
    outline_revision: ArtifactRevision,
) -> dict[str, Any]:
    raw_scenes = document.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ValidationError(
            "generated scene plan must contain scenes"
        )
    candidates = [
        item for item in raw_scenes if isinstance(item, dict)
    ]
    if len(candidates) != len(raw_scenes):
        raise ValidationError(
            "generated scene plan entries must be objects"
        )
    selected = next(
        (
            item
            for item in candidates
            if item.get("id") == current.id
        ),
        None,
    )
    if selected is None and current.order <= len(candidates):
        selected = candidates[current.order - 1]
    if selected is None:
        selected = candidates[0]
    normalized = dict(selected)
    normalized["id"] = current.id
    normalized["order"] = current.order
    normalized["section_id"] = current.section_id
    candidate = _scene_plan(normalized)
    validation_copy = ScenePlan.from_dict(candidate.to_dict())
    validation_copy.order = 1
    validate_scenes(
        ScenesDocument(
            topic=outline_revision.topic_id,
            scenes=[validation_copy],
        ),
        expected_topic=outline_revision.topic_id,
    )
    outline = OutlineDocument.from_dict(
        _mapping(outline_revision.content, "outline")
    )
    if candidate.section_id not in {
        section.id for section in outline.sections
    }:
        raise ValidationError(
            "generated scene references unknown outline section"
        )
    return candidate.to_dict()
