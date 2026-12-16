"""Invalidate downstream outputs when a step or input file changes."""

from core.infrastructure.logging.logger import log
from core.application.config.generation_config_loader import load_generation_config
from core.application.pipeline_operation.clean_pipeline import clean_step_output
from core.application.topic.lifecycle import validate_topic_lifecycle
from core.application.topic.validation import validate_topic_id, validate_topic_input
from core.infrastructure.storage.paths import DATA_DIR
from core.pipeline.pipeline import run
from core.pipeline.readiness import validate_pipeline_readiness
from core.pipeline.dependencies.dependency_graph import build_dependency_graph
from core.pipeline.dependencies.invalidation import collect_downstream_steps
from core.pipeline.artifacts.artifact_map import ARTIFACT_TO_STEP
from core.pipeline.registry.products import DEFAULT_PRODUCT
from exceptions.validation import ValidationError


def validate_update_preflight(
    topic: str,
    *,
    step: str,
    mock: bool,
    product: str,
) -> dict[str, list[str]]:
    """Reject unsafe or unready updates before any output is removed."""
    topic = validate_topic_id(topic)
    graph = build_dependency_graph(product)
    if step not in graph:
        raise ValidationError(
            f"Step '{step}' is not part of product '{product}'. "
            f"Allowed: {sorted(graph)}"
        )

    validate_topic_lifecycle(
        topic,
        mock=mock,
        resume_from=step,
    )

    topic_dir = DATA_DIR / topic
    validate_topic_input(topic, topic_dir)
    config = load_generation_config(topic_dir)
    validate_pipeline_readiness(config, mock=mock, product=product)
    return graph


def update_artifact(topic: str,artifact: str,
    *,mock: bool = False,product: str = DEFAULT_PRODUCT,):

    log(f"[UPDATE] topic={topic} | artifact={artifact}")

    if artifact not in ARTIFACT_TO_STEP:
        raise ValidationError(f"Unknown artifact: {artifact}")

    step = ARTIFACT_TO_STEP[artifact]

    graph = validate_update_preflight(
        topic,
        step=step,
        mock=mock,
        product=product,
    )

    downstream = collect_downstream_steps(graph, step)

    steps_to_clean = {step} | downstream

    log(f"[CLEAN] Steps to clean: {steps_to_clean}")

    for s in steps_to_clean:
        clean_step_output(topic, s)

    log(f"[RUN] Rebuilding from: {step}")

    return run(
        topic=topic,
        resume_from=step,
        mock=mock,
        product=product,)


def update_topic(
    topic: str,
    step: str,
    mock: bool = False,
    fail_fast: bool | None = None,
    product: str = DEFAULT_PRODUCT,
):
    log(f"[UPDATE] topic={topic} | step={step}")

    graph = validate_update_preflight(
        topic,
        step=step,
        mock=mock,
        product=product,
    )

    affected = collect_downstream_steps(graph, step)

    steps_to_clean = {step} | affected

    log(f"[CLEAN] Cleaning steps: {steps_to_clean}")

    # 2. Clean all dependent artifacts
    for s in steps_to_clean:
        clean_step_output(topic, s)

    # 3. Run pipeline from target step
    log(f"[RUN] Rebuilding from step: {step}")

    return run(
        topic=topic,
        resume_from=step,
        mock=mock,
        fail_fast=fail_fast,
        product=product,)
