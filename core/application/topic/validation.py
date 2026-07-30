import re
from pathlib import Path

from core.domain.statuses import ALLOWED_STATUSES
from core.infrastructure.storage.paths import ensure_within_root
from exceptions.validation import ValidationError


TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
REQUIRED_TOPIC_FILES = (
    "topic.yaml",
    "context.txt",
    "config.yaml",
)


def validate_topic_id(topic: str) -> str:
    if topic is None:
        raise ValidationError("Topic name is missing")

    topic_id = str(topic).strip()
    if not topic_id:
        raise ValidationError("Topic name is empty")
    if not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )

    return topic_id


def resolve_topic_path(root: Path, topic: str) -> Path:
    """Resolve a safe topic path within a data or output root."""
    topic = validate_topic_id(topic)
    return ensure_within_root(root / topic, root)


def validate_topic_input(topic: str, topic_dir: Path) -> dict:
    """Validate a topic source package without writing runtime state."""
    topic = validate_topic_id(topic)

    if not topic_dir.exists():
        raise ValidationError(f"Topic folder not found: {topic_dir}")
    if not topic_dir.is_dir():
        raise ValidationError(f"Topic path is not a directory: {topic_dir}")

    validated_files: list[str] = []
    for filename in REQUIRED_TOPIC_FILES:
        path = topic_dir / filename
        if not path.exists():
            raise ValidationError(f"Missing required file: {path}")
        if not path.is_file():
            raise ValidationError(f"Required path is not a file: {path}")
        if path.stat().st_size == 0:
            raise ValidationError(f"Required file is empty: {path}")
        validated_files.append(str(path))

    topic_data = _load_topic_yaml(topic_dir / "topic.yaml", "topic metadata")
    title = str(topic_data.get("title") or "").strip()
    status = str(topic_data.get("status") or "").strip()
    declared_id = str(topic_data.get("id") or "").strip()
    if not title:
        raise ValidationError("topic.yaml must define a non-empty title")
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"topic.yaml status must be one of: {sorted(ALLOWED_STATUSES)}"
        )
    if declared_id and declared_id != topic:
        raise ValidationError(
            f"topic.yaml id '{declared_id}' does not match topic '{topic}'"
        )

    try:
        context = (topic_dir / "context.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Invalid context.txt: {exc}") from exc
    if not context:
        raise ValidationError("context.txt must contain non-empty source context")

    _load_topic_yaml(topic_dir / "config.yaml", "topic config")

    return {
        "topic": topic,
        "topic_dir": str(topic_dir),
        "required_files": list(REQUIRED_TOPIC_FILES),
        "validated_files": validated_files,
    }


def _load_topic_yaml(path: Path, label: str) -> dict:
    try:
        import yaml

        from core.infrastructure.config.yaml_loader import load_yaml_file

        return load_yaml_file(path)
    except ImportError as exc:
        raise ValidationError("PyYAML is required to validate topic YAML files.") from exc
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise ValidationError(f"Invalid {label}: {exc}") from exc
