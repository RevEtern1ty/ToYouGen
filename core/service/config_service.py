"""Read effective topic settings and validate changes before saving them."""

from dataclasses import asdict

import yaml

from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import resolve_topic_path
from core.infrastructure.storage.atomic import atomic_write_text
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


def build_config_report(topic: str) -> dict:
    config = get_effective_config(topic)
    return {
        "topic": topic,
        "ok": True,
        "config": config,
        "errors": [],
    }


def set_topic_config_value(topic: str, key: str, raw_value: str) -> dict:
    topic_dir = resolve_topic_path(DATA_DIR, topic)
    if not topic_dir.exists():
        raise ValidationError(f"Topic data directory does not exist: {topic_dir}")

    config = get_effective_config(topic)
    known_keys = {name for name, _ in flatten_config(config)}
    key = validate_config_key(key, known_keys)
    value = parse_config_value(raw_value)

    config_path = topic_dir / "config.yaml"
    original_text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    topic_config = load_topic_config(config_path)
    set_nested_value(topic_config, key.split("."), value)
    updated_text = dump_topic_config(topic_config)

    try:
        atomic_write_text(config_path, updated_text)
        updated_config = get_effective_config(topic)
    except Exception:
        atomic_write_text(config_path, original_text)
        raise

    return {
        "topic": topic,
        "key": key,
        "value": value,
        "path": str(config_path),
        "config": updated_config,
    }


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


def validate_config_key(key: str, known_keys: set[str]) -> str:
    normalized = str(key or "").strip()
    if not normalized:
        raise ValidationError("Config key is required.")
    if ".." in normalized or normalized.startswith(".") or normalized.endswith("."):
        raise ValidationError("Config key must use dot notation.")
    parts = normalized.split(".")
    if not all(part.replace("_", "").isalnum() for part in parts):
        raise ValidationError("Config key contains unsupported characters.")
    if normalized not in known_keys:
        raise ValidationError(
            "Config key must be one of: " + ", ".join(sorted(known_keys))
        )
    return normalized


def parse_config_value(raw_value: str):
    text = str(raw_value or "").strip()
    if text == "":
        raise ValidationError("Config value is required.")
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValidationError(f"Invalid config value: {exc}") from exc
    if isinstance(value, (list, dict)):
        raise ValidationError("Config value must be a scalar.")
    return value


def load_topic_config(path) -> dict:
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValidationError(f"Could not read topic config: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValidationError("Topic config root must be a mapping.")
    return data


def set_nested_value(data: dict, parts: list[str], value) -> None:
    cursor = data
    for part in parts[:-1]:
        existing = cursor.get(part)
        if existing is None:
            existing = {}
            cursor[part] = existing
        if not isinstance(existing, dict):
            raise ValidationError(f"Config path is not a mapping: {part}")
        cursor = existing
    cursor[parts[-1]] = value


def dump_topic_config(data: dict) -> str:
    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )
