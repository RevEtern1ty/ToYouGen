"""Summarize generated script content and associated artifacts."""

from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.application.config.generation_config_loader import load_generation_config
from core.pipeline.planning.plan import (
    build_pipeline_plan,
    read_structured_scene_count,
)
from core.infrastructure.logging.logger import log
from core.pipeline.registry.products import DEFAULT_PRODUCT
from exceptions.validation import ValidationError


def inspect_topic(topic: str, product: str = DEFAULT_PRODUCT) -> None:
    topic = validate_topic_id(topic)
    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)

    log(f"[INSPECT] {topic}\n")

    if not topic_dir.exists():
        raise ValidationError(f"Topic output directory does not exist: {topic_dir}")

    script_path = topic_dir / "script.txt"

    if not script_path.exists():
        raise ValidationError(f"Cannot inspect topic without script.txt: {script_path}")

    log("[OK] script.txt found")

    config = load_generation_config(resolve_topic_path(DATA_DIR, topic))
    plan = build_pipeline_plan(
        script_path,
        config,
        product=product,
        scene_count=read_structured_scene_count(topic_dir / "scenes.json"),
    )

    log("\n[PLAN]")
    log(f"Product: {product}")
    log(f"Scenes: {plan['scene_count']}")
    if product in {"video", "all"}:
        log(f"Images: {plan['total_images']}")
    log(f"Est time: {plan['estimated_time_sec']}s")

    log("\n[CONFIG]")
    log(f"images_per_scene: {config.images.images_per_scene}")
    log(f"image_workers: {config.images.workers}")
    log(f"tts_workers: {config.tts.workers}")
