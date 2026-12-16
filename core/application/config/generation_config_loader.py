"""Load layered generation settings and validate the resulting configuration."""

from pathlib import Path

import yaml

from core.domain.config.generation_config import GenerationConfig
from core.infrastructure.config.yaml_loader import load_yaml_file
from core.infrastructure.storage.paths import BASE_DIR
from exceptions.validation import ValidationError

APP_CONFIG_PATH = BASE_DIR / "core" / "config" / "app.yaml"
LOCAL_APP_CONFIG_PATH = BASE_DIR / "core" / "config" / "app.local.yaml"

def deep_merge(base: dict, override: dict) -> dict:
    """
    Recursively merge two dictionaries.
    Values from override win over base.
    """
    result = dict(base)

    for key, value in override.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value

    return result


def load_generation_config(topic_dir: Path) -> GenerationConfig:
    """
    Load effective generation config for topic.

    Priority:
        topic config > app.yaml > dataclass defaults
    """

    topic_config_path = topic_dir / "config.yaml"
    try:
        app_data = load_yaml_file(APP_CONFIG_PATH, missing_ok=True)
        local_data = load_yaml_file(LOCAL_APP_CONFIG_PATH, missing_ok=True)
        topic_data = load_yaml_file(topic_config_path, missing_ok=True)

        merged = deep_merge(app_data, local_data)
        merged = deep_merge(merged, topic_data)
        return GenerationConfig.from_dict(merged)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise ValidationError(
            f"Invalid generation config for {topic_dir.name}: {exc}"
        ) from exc
