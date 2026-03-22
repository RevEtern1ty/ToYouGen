from dataclasses import dataclass
from enum import Enum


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