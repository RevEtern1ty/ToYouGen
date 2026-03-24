import re
from datetime import datetime,timezone

from pathlib import Path
from core.infrastructure.storage.topic_registry import register_topic
from core.infrastructure.storage.paths import DATA_DIR
from exceptions.validation import ValidationError
from core.infrastructure.logging.logger import log

TOPIC_YAML_TEMPLATE = """\
id: {topic_id}
title: {title}
status: {status}
created_at: {created_at}
"""

CONFIG_YAML_TEMPLATE = """\
generation:
  scenes_per_script: auto
  images_per_scene: 2
  image_workers: 4
  tts_workers: 2

output:
  shorts_count: 3

content:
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

def init_topic(topic_raw: str,*,title: str | None = None,status: str = "draft",
    niche: str | None = None,cluster: str | None = None,
               episode: int | None = None,overwrite: bool = False,) -> Path:

    """
       Create initial topic structure in data/<topic>/ and
        register the topic in the global topics registry.

        This is the entry point for creating new topics.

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
    created_at = datetime.now(timezone.utc).isoformat()

    topic_yaml = TOPIC_YAML_TEMPLATE.format(
        topic_id=topic_id,
        title=resolved_title,
        status=status,
        created_at=created_at,)

    (topic_dir / "topic.yaml").write_text(topic_yaml, encoding="utf-8")

    (topic_dir / "config.yaml").write_text(
        CONFIG_YAML_TEMPLATE,
        encoding="utf-8",)

    context = DEFAULT_CONTEXT.get(topic_id, DEFAULT_CONTEXT["default"])

    (topic_dir / "context.txt").write_text(
        context,
        encoding="utf-8",)

    register_topic(
        topic_id,
        title=resolved_title,
        status=status,
        niche=niche,
        cluster=cluster,
        episode=episode,
        overwrite=overwrite,)


    log(f"✅ Topic initialized | topic={topic_id} | dir={topic_dir}")
    log(f"🗂️ Registry updated | topics.yaml -> {topic_id} [{status}]")
    return topic_dir
