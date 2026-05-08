from pathlib import Path

from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.topic_registry import list_topics
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.planning.plan import build_pipeline_plan
from core.application.config.generation_config_loader import load_generation_config


def get_topic_status(topic: str) -> dict:
    """
    Build structured status for a topic.
    """

    topic_dir = OUTPUT_DIR / topic

    topics = list_topics()
    entry = topics.get(topic)

    if not entry:
        raise ValueError(f"Topic not found: {topic}")

    artifacts = discover_artifacts(topic_dir)

    # --- PLAN ---
    plan = None
    script_path = artifacts.get("script_path")

    if script_path:
        config = load_generation_config(topic_dir)
        plan = build_pipeline_plan(script_path, config)

    # --- STEPS ---
    steps = []

    # structured text
    steps.append({
        "name": "generate_outline",
        "status": "done" if "outline_path" in artifacts else "missing",})

    steps.append({
        "name": "generate_scenes",
        "status": "done" if "scenes_path" in artifacts else "missing",})

    steps.append({
        "name": "generate_scene_scripts",
        "status": "done" if "scene_scripts_path" in artifacts else "missing",})

    steps.append({
        "name": "assemble_script",
        "status": "done" if "script_path" in artifacts else "missing",})

    # tts
    steps.append({
        "name": "tts_generate",
        "status": "done" if "audio_path" in artifacts else "missing",})

    # images
    if "images_dir" in artifacts:
        images_dir = Path(artifacts["images_dir"])
        generated = len(list(images_dir.glob("*.png")))

        total = plan["total_images"] if plan else None

        steps.append({
            "name": "generate_images",
            "status": "done" if total and generated >= total else "partial",
            "generated": generated,
            "total": total,})
    else:
        steps.append({
            "name": "generate_images",
            "status": "missing",})

    # video
    steps.append({
        "name": "generate_video",
        "status": "done" if "video_path" in artifacts else "missing",})

    return {
        "topic": topic,
        "status": entry.status,
        "artifacts": artifacts,
        "plan": plan,
        "steps": steps,}
