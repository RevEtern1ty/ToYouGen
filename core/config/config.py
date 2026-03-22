import copy
import os
import yaml

from dataclasses import dataclass
from enum import Enum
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

def load_yaml(path: str) -> dict:
    """
    Load a YAML file and return contents as a dictionary.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing config file: {path}")

    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def load_config(topic: str) -> dict:
    """
    Loads the config.yaml file for the given topic inside data/{topic}/otiot
    """
    return load_yaml(os.path.join("data", topic, "config.yaml"))

def load_facts(topic: str) -> dict:
    """
    Loads the facts.yaml file for the given topic inside data/{topic}/
    """
    return load_yaml(os.path.join("data", topic, "facts.yaml"))

def load_context(topic: str) -> str:
    """
    Loads the context.txt file for the given topic inside data/{topic}/
    Returns it as a plain text string.
    """
    path = os.path.join("data", topic, "context.txt")
    if not os.path.exists(path):
        return ""

    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()