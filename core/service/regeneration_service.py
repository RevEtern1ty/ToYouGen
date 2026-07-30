from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.pipeline.artifacts.artifacts import ARTIFACTS_BY_KEY, ALL_ARTIFACT_KEYS
from core.pipeline.dependencies.invalidation import collect_downstream_steps
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.registry.step_registry import build_pipeline_steps
from exceptions.validation import ValidationError


TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def build_downstream_regeneration_plan(
    topic: str,
    artifact_key: str,
    *,
    product: str = DEFAULT_PRODUCT,
) -> dict[str, Any]:
    """Plan which steps should be rebuilt after a changed artifact."""

    topic = validate_topic_id(topic)
    artifact_key = validate_artifact_key(artifact_key)
    steps = build_pipeline_steps(product)
    graph = {step.name: list(step.depends_on) for step in steps}
    ordered_step_names = [step.name for step in steps]
    producer_step = ARTIFACTS_BY_KEY[artifact_key].producer

    if producer_step not in graph:
        raise ValidationError(
            f"Artifact '{artifact_key}' is not produced by product '{product}'."
        )

    downstream = collect_downstream_steps(graph, producer_step)
    ordered_downstream = [
        step_name for step_name in ordered_step_names if step_name in downstream
    ]
    start_step = ordered_downstream[0] if ordered_downstream else None

    return {
        "topic": topic,
        "product": product,
        "artifact_key": artifact_key,
        "artifact_path": ARTIFACTS_BY_KEY[artifact_key].path,
        "producer_step": producer_step,
        "start_step": start_step,
        "clean_steps": ordered_downstream,
        "downstream_steps": ordered_downstream,
        "no_op": not ordered_downstream,
        "requires_regeneration": bool(ordered_downstream),
        "plan_command_tail": _regeneration_command_tail(
            topic,
            artifact_key,
            product=product,
            plan=True,
        ),
        "run_command_tail": _regeneration_command_tail(
            topic,
            artifact_key,
            product=product,
            plan=False,
        ),
    }


def regenerate_downstream(
    topic: str,
    artifact_key: str,
    *,
    mock: bool = False,
    product: str = DEFAULT_PRODUCT,
    fail_fast: bool | None = None,
):
    """Clean and rebuild only steps downstream of a changed artifact."""

    plan = build_downstream_regeneration_plan(
        topic,
        artifact_key,
        product=product,
    )
    producer_step = plan["producer_step"]
    _validate_update_preflight(
        topic,
        step=producer_step,
        mock=mock,
        product=product,
    )
    _validate_current_artifact(topic, artifact_key)

    if plan["no_op"]:
        log(
            "[REGENERATE] No downstream steps | "
            f"topic={topic} | artifact={artifact_key}"
        )
        return None

    log(
        "[REGENERATE] Downstream rebuild | "
        f"topic={topic} | artifact={artifact_key} | "
        f"start={plan['start_step']}"
    )
    log(f"[CLEAN] Downstream steps to clean: {plan['clean_steps']}")

    for step_name in plan["clean_steps"]:
        _clean_step_output(topic, step_name)

    return _run_pipeline(
        topic=topic,
        resume_from=plan["start_step"],
        mock=mock,
        fail_fast=fail_fast,
        product=product,
    )


def format_downstream_regeneration_plan(plan: dict[str, Any]) -> list[str]:
    lines = [
        "[PLAN] Downstream regeneration",
        f"Topic: {plan['topic']}",
        f"Product: {plan['product']}",
        f"Artifact: {plan['artifact_key']} -> {plan['artifact_path']}",
        f"Producer step: {plan['producer_step']}",
    ]
    if plan["no_op"]:
        lines.append("Downstream steps: none")
        return lines

    lines.append(f"Start step: {plan['start_step']}")
    lines.append("Clean/rebuild steps:")
    for step_name in plan["downstream_steps"]:
        lines.append(f"- {step_name}")
    lines.append("Plan command:")
    lines.append("python -m cli.main " + " ".join(plan["plan_command_tail"]))
    lines.append("Run command:")
    lines.append("python -m cli.main " + " ".join(plan["run_command_tail"]))
    return lines


def _regeneration_command_tail(
    topic: str,
    artifact_key: str,
    *,
    product: str,
    plan: bool,
) -> list[str]:
    command = [
        "regenerate",
        "downstream",
        topic,
        artifact_key,
        "--product",
        product,
        "--mock",
    ]
    if plan:
        command.extend(["--plan", "--json"])
    else:
        command.append("--fail-fast")
    return command


def emit_downstream_regeneration_plan(
    plan: dict[str, Any],
    *,
    json_output: bool = False,
) -> None:
    if json_output:
        print(json.dumps(plan, indent=2, sort_keys=True))
        return
    for line in format_downstream_regeneration_plan(plan):
        log(line)


def validate_artifact_key(value: str) -> str:
    artifact_key = str(value or "").strip()
    if artifact_key not in ALL_ARTIFACT_KEYS:
        raise ValidationError(
            "Artifact key must be one of: " + ", ".join(ALL_ARTIFACT_KEYS)
        )
    return artifact_key


def validate_topic_id(topic: str) -> str:
    topic_id = str(topic or "").strip()
    if not topic_id:
        raise ValidationError("Topic name is empty")
    if not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )
    return topic_id


def _validate_current_artifact(topic: str, artifact_key: str) -> None:
    from core.pipeline.artifacts.validation import validate_artifact

    topic = validate_topic_id(topic)
    artifact_key = validate_artifact_key(artifact_key)
    spec = ARTIFACTS_BY_KEY[artifact_key]
    path = ensure_within_root(OUTPUT_DIR / topic / spec.path, OUTPUT_DIR / topic)
    validate_artifact(artifact_key, Path(path))


def _validate_update_preflight(*args, **kwargs):
    from core.application.pipeline_operation.update_pipeline import validate_update_preflight

    return validate_update_preflight(*args, **kwargs)


def _clean_step_output(*args, **kwargs):
    from core.application.pipeline_operation.clean_pipeline import clean_step_output

    return clean_step_output(*args, **kwargs)


def _run_pipeline(*args, **kwargs):
    from core.pipeline.pipeline import run

    return run(*args, **kwargs)
