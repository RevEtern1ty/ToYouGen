"""Report topic status and the current state of its generated files."""

from core.application.pipeline_operation.health_pipeline import (
    analyze_artifacts,
    build_steps,
)
from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.topic_registry import list_topics
from core.pipeline.artifacts import (
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_PATH,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.planning.plan import build_pipeline_plan
from core.pipeline.result import read_pipeline_product
from core.application.config.generation_config_loader import load_generation_config
from core.production.content.script_fact_check.report_writer import (
    read_fact_report_summary,
)
from exceptions.validation import ValidationError


def get_topic_status(topic: str) -> dict:
    """
    Build structured status for a topic.
    """

    topic = validate_topic_id(topic)

    topics = list_topics()
    entry = topics.get(topic)

    if not entry:
        raise ValidationError(f"Topic not found: {topic}")

    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)

    artifacts = discover_artifacts(topic_dir)
    product = read_pipeline_product(topic_dir)

    analyzed = analyze_artifacts(topic_dir)

    # --- PLAN ---
    plan = None
    script_path = artifacts.get(SCRIPT_PATH)

    if script_path:
        config = load_generation_config(resolve_topic_path(DATA_DIR, topic))
        plan = build_pipeline_plan(
            script_path,
            config,
            product=product,
            scene_count=analyzed["scene_count"] or None,
        )

    # --- STEPS ---
    steps = build_steps(analyzed, plan, product)

    return {
        "topic": topic,
        "status": entry.status,
        "product": product,
        "artifacts": artifacts,
        "fact_check": read_fact_report_summary(
            artifacts.get(SCRIPT_FACT_REPORT_PATH)
        ),
        "plan": plan,
        "steps": steps,}
