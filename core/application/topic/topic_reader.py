from pathlib import Path
from core.infrastructure.config.yaml_loader import load_yaml_file


def load_topic_config(topic_dir: Path) -> dict:
    return load_yaml_file(topic_dir / "config.yaml")


def load_facts(topic_dir: Path) -> dict:
    return load_yaml_file(topic_dir / "facts.yaml")


def load_context(topic_dir: Path) -> str:
    path = topic_dir / "context.txt"

    if not path.exists():
        return ""

    return path.read_text(encoding="utf-8").strip()