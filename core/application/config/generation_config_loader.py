import copy
import yaml
from pathlib import Path

from core.domain.config.generation_config import GenerationConfig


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
    config_path = topic_dir / "config.yaml"

    if not config_path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)

    data = yaml.safe_load(config_path.read_text()) or {}
    gen = data.get("generation", {})

    config = GenerationConfig(
        scenes_per_script=gen.get("scenes_per_script", "auto"),
        images_per_scene=gen.get("images_per_scene", 2),
        image_workers=gen.get("image_workers", 4),
        tts_workers=gen.get("tts_workers", 2),
        show_progress=data.get("progress", {}).get("show_progress", True),
        max_images=gen.get("max_images", 300),
        max_scenes=gen.get("max_scenes", 50),
        max_duration_sec=gen.get("max_duration_sec", 600),)

    config.validate()
    return config