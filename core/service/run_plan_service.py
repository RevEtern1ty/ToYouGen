from __future__ import annotations

from pathlib import Path

from core.application.config.generation_config_loader import load_generation_config
from core.application.pipeline_operation.auto_resume import resolve_auto_resume_step
from core.application.topic.lifecycle import validate_topic_lifecycle
from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.provenance import (
    build_execution_provenance,
    read_execution_fingerprint,
)
from core.pipeline.readiness import validate_pipeline_readiness
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.registry.step_registry import StepDefinition, build_pipeline_steps
from exceptions.validation import ValidationError


def build_run_plan(
    topic: str,
    *,
    mock: bool = False,
    product: str = DEFAULT_PRODUCT,
    fail_fast: bool | None = None,
    resume_from: str | None = None,
    until_step: str | None = None,
) -> dict:
    """Build the step plan a mutating run would follow without writing output."""

    topic = validate_topic_id(topic)
    mode = "MOCK" if mock else "REAL"
    data_topic_dir = DATA_DIR / topic
    output_topic_dir = OUTPUT_DIR / topic

    if not data_topic_dir.exists() or not data_topic_dir.is_dir():
        raise ValidationError(f"Topic data directory does not exist: {data_topic_dir}")

    config = load_generation_config(data_topic_dir)
    execution_profile = validate_pipeline_readiness(
        config,
        mock=mock,
        product=product,
    )
    topic_status_at_start = validate_topic_lifecycle(
        topic,
        mock=mock,
        dry_run=False,
        resume_from=resume_from,
    )

    provenance = build_execution_provenance(
        data_topic_dir,
        config,
        mode=mode,
        product=product,
        text_provider=execution_profile.text_provider,
    )
    discovered_artifacts = discover_artifacts(output_topic_dir)
    previous_fingerprint = read_execution_fingerprint(output_topic_dir)
    provenance_matches = previous_fingerprint == provenance["fingerprint"]
    usable_artifacts = (
        discovered_artifacts
        if not discovered_artifacts or provenance_matches
        else {}
    )

    resolved_resume_from = resume_from
    resume_note = None
    if discovered_artifacts and not provenance_matches and resume_from is not None:
        resolved_resume_from = None
        resume_note = f"Ignored stale resume request: {resume_from}"

    if resolved_resume_from == "auto":
        auto_step = resolve_auto_resume_step(topic, product=product)
        if auto_step:
            resolved_resume_from = auto_step
            resume_note = f"AUTO resume resolved to {auto_step}"
        else:
            resolved_resume_from = None
            resume_note = "Nothing to resume"

    steps = _select_steps(build_pipeline_steps(product), resolved_resume_from, until_step)
    planned_steps = _plan_steps(steps, usable_artifacts)

    return {
        "topic": topic,
        "mode": mode,
        "product": product,
        "text_provider": execution_profile.text_provider,
        "topic_status_at_start": topic_status_at_start,
        "fail_fast": config.pipeline.fail_fast if fail_fast is None else fail_fast,
        "resume_from": resolved_resume_from,
        "until_step": until_step,
        "resume_note": resume_note,
        "provenance_matches": provenance_matches,
        "discovered_artifact_count": len(discovered_artifacts),
        "usable_artifact_count": len(usable_artifacts),
        "ignored_artifact_count": len(discovered_artifacts) - len(usable_artifacts),
        "steps": planned_steps,
        "artifact_states": _artifact_states(topic, output_topic_dir),
    }


def format_run_plan(plan: dict) -> list[str]:
    lines = [
        "[PLAN] Pipeline execution plan",
        f"Topic: {plan['topic']}",
        f"Product: {plan['product']}",
        f"Mode: {plan['mode']}",
        f"Text provider: {plan['text_provider']}",
        f"Fail fast: {plan['fail_fast']}",
        f"Provenance matches: {plan['provenance_matches']}",
        (
            "Artifacts: "
            f"{plan['usable_artifact_count']} usable, "
            f"{plan['ignored_artifact_count']} ignored as stale"
        ),
    ]
    if plan.get("topic_status_at_start"):
        lines.append(f"Topic status at start: {plan['topic_status_at_start']}")
    if plan.get("resume_from"):
        lines.append(f"Resume from: {plan['resume_from']}")
    if plan.get("until_step"):
        lines.append(f"Until step: {plan['until_step']}")
    if plan.get("resume_note"):
        lines.append(f"Note: {plan['resume_note']}")
    if plan.get("artifact_states"):
        lines.append("Editable artifacts:")
        for artifact in plan["artifact_states"]:
            label = artifact["kind"]
            if artifact.get("item_id"):
                label += f"/{artifact['item_id']}"
            lines.append(f"- {label}: {artifact['state']}")

    lines.append("Steps:")
    for step in plan["steps"]:
        reason = f" | {step['reason']}" if step.get("reason") else ""
        lines.append(f"- {step['action']:<13} {step['name']}{reason}")

    return lines


def _select_steps(
    steps: list[StepDefinition],
    resume_from: str | None,
    until_step: str | None = None,
) -> list[StepDefinition]:
    step_names = [step.name for step in steps]
    start_index = 0

    if resume_from:
        if resume_from not in step_names:
            raise ValidationError(
                f"Unknown resume step '{resume_from}'. Allowed: {step_names}"
            )
        start_index = step_names.index(resume_from)

    end_index = len(steps)
    if until_step:
        if until_step not in step_names:
            raise ValidationError(
                f"Unknown until step '{until_step}'. Allowed: {step_names}"
            )
        end_index = step_names.index(until_step) + 1

    if end_index <= start_index:
        raise ValidationError(
            f"Invalid step range: from '{resume_from}' to '{until_step}'"
        )

    return steps[start_index:end_index]


def _plan_steps(
    steps: list[StepDefinition],
    usable_artifacts: dict[str, str],
) -> list[dict]:
    available = set(usable_artifacts)
    scheduled_outputs: set[str] = set()
    scheduled_steps: set[str] = set()
    planned = []

    for step in steps:
        missing_requires = [
            key
            for key in step.requires
            if key not in available and key not in scheduled_outputs
        ]
        dependency_rebuilt = any(name in scheduled_steps for name in step.depends_on)
        outputs_complete = bool(step.produces) and all(
            key in available for key in step.produces
        )

        if missing_requires:
            action = "blocked"
            reason = "missing requirements: " + ", ".join(missing_requires)
        elif outputs_complete and not dependency_rebuilt:
            action = "skip_existing"
            reason = "declared outputs are complete"
        else:
            action = "would_run"
            reason = (
                "no declared outputs"
                if not step.produces
                else "missing or dependency-rebuilt outputs"
            )
            scheduled_steps.add(step.name)
            scheduled_outputs.update(step.produces)

        planned.append(
            {
                "name": step.name,
                "action": action,
                "requires": list(step.requires),
                "produces": list(step.produces),
                "reason": reason,
            }
        )

    return planned


def _artifact_states(topic: str, output_topic_dir: Path) -> list[dict]:
    revisions = RevisionStore(OUTPUT_DIR)
    drafts = DraftStore(OUTPUT_DIR)
    approvals = ApprovalStore(OUTPUT_DIR)
    refs = [
        ArtifactRef(ArtifactKind.OUTLINE),
        ArtifactRef(ArtifactKind.SCENES),
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
    ]
    scene_scripts_root = (
        output_topic_dir / "text_factory" / "artifacts" / "scene_script"
    )
    if scene_scripts_root.is_dir():
        refs.extend(
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, child.name)
            for child in sorted(scene_scripts_root.iterdir())
            if child.is_dir() and not child.name.startswith(".")
        )

    states = []
    for ref in refs:
        approval_path = approvals.approval_path(topic, ref)
        draft_path = drafts.current_draft_path(topic, ref)
        revision_items = revisions.list_revisions(topic, ref)
        if approval_path.exists():
            approval = approvals.load_approval(topic, ref)
            state = (
                "stale"
                if approval.metadata.get("is_stale") is True
                else "approved"
            )
        elif draft_path.exists():
            state = "draft"
        elif revision_items:
            state = "generated"
        elif _legacy_path(output_topic_dir, ref).exists():
            state = "legacy_unmigrated"
        else:
            state = "missing"
        states.append(
            {
                "kind": ref.kind.value,
                "item_id": ref.item_id,
                "state": state,
                "revision_count": len(revision_items),
                "requires_approval": state in {"generated", "draft", "stale"},
            }
        )
    return states


def _legacy_path(topic_root: Path, artifact_ref: ArtifactRef) -> Path:
    return topic_root / {
        ArtifactKind.OUTLINE: "outline.json",
        ArtifactKind.SCENES: "scenes.json",
        ArtifactKind.SCENE_SCRIPT: "scene_scripts.json",
        ArtifactKind.FINAL_SCRIPT: "script.txt",
    }[artifact_ref.kind]
