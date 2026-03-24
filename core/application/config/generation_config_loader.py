import yaml
from pathlib import Path

from core.domain.config.generation_config import GenerationConfig
from core.config.app_config_loader import load_app_config


DEFAULT_CONFIG = GenerationConfig(
    scenes_per_script="auto",
    images_per_scene=2,
    image_workers=4,
    tts_workers=2,
    show_progress=True,
    max_images=300,
    max_scenes=50,
    max_duration_sec=600,)


def load_generation_config(topic_dir: Path) -> GenerationConfig:
    app_config = load_app_config()

    config_path = topic_dir / "config.yaml"
    topic_data = {}

    if config_path.exists():
        topic_data = yaml.safe_load(config_path.read_text()) or {}

    gen_global = app_config.get("generation", {})
    gen_topic = topic_data.get("generation", {})

    # MERGE (topic overrides global)
    merged = {**gen_global, **gen_topic}

    config = GenerationConfig(
        scenes_per_script=merged.get("scenes_per_script", "auto"),
        images_per_scene=merged.get("images_per_scene", 2),
        image_workers=merged.get("image_workers", 4),
        tts_workers=merged.get("tts_workers", 2),
        show_progress=app_config.get("progress", {}).get("show_progress", True),
        max_images=app_config.get("limits", {}).get("max_images", 300),
        max_scenes=app_config.get("limits", {}).get("max_scenes", 50),
        max_duration_sec=app_config.get("limits", {}).get("max_duration_sec", 600),)

    config.validate()
    return config