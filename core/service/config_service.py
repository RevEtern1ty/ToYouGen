from dataclasses import asdict

from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import resolve_topic_path
from core.infrastructure.storage.paths import DATA_DIR
from exceptions.validation import ValidationError


def get_effective_config(topic: str) -> dict:
    """
    Load effective generation config for a topic and return it as a dictionary.

    Effective config includes:
    - dataclass defaults
    - global app.yaml
    - optional app.local.yaml
    - topic config.yaml
    """
    topic_dir = resolve_topic_path(DATA_DIR, topic)

    if not topic_dir.exists():
        raise ValidationError(f"Topic data directory does not exist: {topic_dir}")

    config = load_generation_config(topic_dir)

    return asdict(config)


def flatten_config(data: dict, prefix: str = "") -> list[tuple[str, object]]:
    """
    Flatten nested config dict into list of dot-notated key-value pairs.

    Example:
        {"images": {"workers": 4}}
    becomes:
        [("images.workers", 4)]
    """
    rows = []

    for key, value in data.items():
        full_key = f"{prefix}.{key}" if prefix else key

        if isinstance(value, dict):
            rows.extend(flatten_config(value, full_key))
        else:
            rows.append((full_key, value))

    return rows
