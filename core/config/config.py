import copy
from dataclasses import dataclass
from enum import Enum
import yaml
from pathlib import Path

class SceneMode(str, Enum):
    AUTO = "auto"
    FIXED = "fixed"

@dataclass
class GenerationConfig:
    scenes_per_script: str
    images_per_scene: int
    image_workers: int
    tts_workers: int
    show_progress: bool
    max_images: int
    max_scenes: int
    max_duration_sec: int

    def validate(self):
        if self.images_per_scene <= 0:
            raise ValueError("images_per_scene must be > 0")

        if self.image_workers <= 0:
            raise ValueError("image_workers must be > 0")

        if self.max_images <= 0:
            raise ValueError("max_images must be > 0")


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

    return GenerationConfig(
        scenes_per_script=gen.get("scenes_per_script", "auto"),
        images_per_scene=gen.get("images_per_scene", 2),
        image_workers=gen.get("image_workers", 4),
        tts_workers=gen.get("tts_workers", 2),
        show_progress=data.get("progress", {}).get("show_progress", True),
        max_images=gen.get("max_images", 300),
        max_scenes=gen.get("max_scenes", 50),
        max_duration_sec=gen.get("max_duration_sec", 600),)