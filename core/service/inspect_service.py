from core.infrastructure.storage.paths import OUTPUT_DIR
from core.application.config.generation_config_loader import load_generation_config
from core.pipeline.planning.plan import build_pipeline_plan
from core.infrastructure.logging.logger import log


def inspect_topic(topic: str) -> None:
    topic_dir = OUTPUT_DIR / topic

    log(f"🔍 INSPECT | {topic}\n")

    if not topic_dir.exists():
        log("❌ Topic not found")
        return

    script_path = topic_dir / "script.txt"

    if not script_path.exists():
        log("✖ script.txt not found")
        log("👉 Cannot build plan")
        return

    log("✔ script.txt found")

    config = load_generation_config(topic_dir)
    plan = build_pipeline_plan(script_path, config)

    log("\n📊 PLAN")
    log(f"Scenes: {plan['scene_count']}")
    log(f"Images: {plan['total_images']}")
    log(f"Est time: {plan['estimated_time_sec']}s")

    log("\n⚙ CONFIG")
    log(f"images_per_scene: {config.images_per_scene}")
    log(f"image_workers: {config.image_workers}")
    log(f"tts_workers: {config.tts_workers}")