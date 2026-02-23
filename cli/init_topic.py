import argparse
import re
from pathlib import Path

from core.paths import DATA_DIR
from exceptions.validation import ValidationError
from utils.logger import log

TOPIC_YAML_TEMPLATE = """\
id: {topic_id}
title: {title}
status: ready
"""

CONFIG_YAML_TEMPLATE = """\
language: en
style: documentary
voice: mock
"""

DEFAULT_CONTEXT :dict[str, str] = {
    "napoleon": """\
Napoleon Bonaparte was born in Corsica.
He became Emperor of France in 1804.
He was defeated at the Battle of Waterloo in 1815.
""",
    "chernobyl": """\
The Chernobyl disaster happened in 1986 in the Ukrainian SSR.
It involved a reactor explosion and fire that released radioactive material.
It is considered one of the worst nuclear accidents in history.
""",
    "moon_landing": """\
Apollo 11 landed on the Moon in 1969.
Neil Armstrong became the first person to walk on the Moon.
The mission returned safely to Earth.
""",
    "default": """\
This is a demo context.
""",
}


def slugify(raw: str) -> str:
    """
    Convert user input into a safe topic id for folder name.
    Allowed chars: a-z, 0-9, underscore.
    """
    if raw is None:
        raise ValidationError("Topic id is missing")

    text = raw.strip().lower().replace(" ", "_")
    text = re.sub(r"[^a-z0-9_]+", "", text)

    if not text:
        raise ValidationError("Invalid topic id (empty after normalization)")

    return text


def write_text_file(path: Path, content: str, *, overwrite: bool) -> None:
    """
    Write a text file. If overwrite=False and file exists -> fail.
    """
    if path.exists() and not overwrite:
        raise ValidationError(f"File already exists: {path}")
    path.write_text(content, encoding="utf-8")


def init_topic(topic_raw: str, *, title: str | None = None, overwrite: bool = False) -> Path:
    """
    Create initial topic structure in data/<topic>/:
      - topic.yaml
      - config.yaml
      - context.txt
    """
    topic_id = slugify(topic_raw)
    topic_dir = DATA_DIR / topic_id

    if topic_dir.exists() and not overwrite:
        raise ValidationError(f"Topic already exists: {topic_dir} (use --overwrite)")

    topic_dir.mkdir(parents=True, exist_ok=True)

    resolved_title = title or topic_id.replace("_", " ").title()

    write_text_file(
        topic_dir / "topic.yaml",
        TOPIC_YAML_TEMPLATE.format(topic_id=topic_id, title=resolved_title),
        overwrite=overwrite,)

    write_text_file(topic_dir / "config.yaml", CONFIG_YAML_TEMPLATE, overwrite=overwrite)
    context_text = DEFAULT_CONTEXT.get(topic_id, DEFAULT_CONTEXT["default"])
    write_text_file(topic_dir / "context.txt", context_text, overwrite=overwrite)

    log(f"✅ Topic initialized | topic={topic_id} | dir={topic_dir}")
    return topic_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a topic in data/<topic>/")
    parser.add_argument("topic", help="Topic id (folder name)")
    parser.add_argument("--title", default=None, help="Human readable title")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    init_topic(args.topic, title=args.title, overwrite=args.overwrite)


if __name__ == "__main__":
    main()