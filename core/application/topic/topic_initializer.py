import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import yaml

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR
from core.infrastructure.storage.topic_registry import (
    register_topic,
    validate_topic_registration,
)
from exceptions.validation import ValidationError


CONFIG_YAML_TEMPLATE = """\
script:
  scene_mode: auto
  fixed_scene_count: null
  max_scenes: 50
  generation:
    provider: mock
    endpoint: http://localhost:11434/api/generate
    model: llama3.1:8b
    timeout_sec: 30
    temperature: 0.7

images:
  images_per_scene: 2
  workers: 4
  max_images: 300

tts:
  workers: 2
  voice: default
  speed: 1.0

pipeline:
  show_progress: true
  retry_count: 3
  step_timeout_sec: 120
  fail_fast: true
"""

DEFAULT_CONTEXT: dict[str, str] = {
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
    """Convert user input into a safe topic id."""
    if raw is None:
        raise ValidationError("Topic id is missing")

    text = raw.strip().lower().replace(" ", "_")
    text = re.sub(r"[^a-z0-9_]+", "", text)
    if not text:
        raise ValidationError("Invalid topic id (empty after normalization)")
    return text


def init_topic(
    topic_raw: str,
    *,
    title: str | None = None,
    status: str = "draft",
    niche: str | None = None,
    cluster: str | None = None,
    episode: int | None = None,
    overwrite: bool = False,
    data_dir: Path | None = None,
    topics_file: Path | None = None,
) -> Path:
    """Create and register a complete topic package atomically."""
    resolved_data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
    resolved_topics_file = (
        Path(topics_file) if topics_file is not None else None
    )
    topic_id = slugify(topic_raw)
    topic_dir = resolved_data_dir / topic_id
    resolved_title = title or topic_id.replace("_", " ").title()

    if topic_dir.exists() and not topic_dir.is_dir():
        raise ValidationError(f"Topic path is not a directory: {topic_dir}")
    if topic_dir.exists() and not overwrite:
        raise ValidationError(f"Topic already exists: {topic_dir} (use --overwrite)")
    validate_topic_registration(
        topic_id,
        status=status,
        overwrite=overwrite,
        topics_file=resolved_topics_file,
    )

    resolved_data_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(
        tempfile.mkdtemp(
            prefix=f".{topic_id}.init-",
            dir=resolved_data_dir,
        )
    )
    backup_dir: Path | None = None

    try:
        if topic_dir.exists():
            shutil.copytree(topic_dir, staging_dir, dirs_exist_ok=True)
        _write_topic_files(
            staging_dir,
            topic_id=topic_id,
            title=resolved_title,
            status=status,
        )

        if topic_dir.exists():
            backup_dir = (
                resolved_data_dir / f".{topic_id}.backup-{uuid4().hex}"
            )
            topic_dir.replace(backup_dir)
        staging_dir.replace(topic_dir)

        try:
            register_topic(
                topic_id,
                title=resolved_title,
                status=status,
                niche=niche,
                cluster=cluster,
                episode=episode,
                overwrite=overwrite,
                topics_file=resolved_topics_file,
            )
        except Exception:
            if topic_dir.exists():
                shutil.rmtree(topic_dir)
            if backup_dir and backup_dir.exists():
                backup_dir.replace(topic_dir)
            raise

        if backup_dir and backup_dir.exists():
            shutil.rmtree(backup_dir)
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        if backup_dir and backup_dir.exists() and not topic_dir.exists():
            backup_dir.replace(topic_dir)

    log(f"Topic initialized | topic={topic_id} | dir={topic_dir}")
    log(f"Registry updated | topics.yaml -> {topic_id} [{status}]")
    return topic_dir


def _write_topic_files(
    topic_dir: Path,
    *,
    topic_id: str,
    title: str,
    status: str,
) -> None:
    created_at = datetime.now(timezone.utc).isoformat()
    metadata = {
        "id": topic_id,
        "title": title,
        "status": status,
        "created_at": created_at,
    }
    (topic_dir / "topic.yaml").write_text(
        yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (topic_dir / "config.yaml").write_text(CONFIG_YAML_TEMPLATE, encoding="utf-8")
    context = DEFAULT_CONTEXT.get(topic_id, DEFAULT_CONTEXT["default"])
    (topic_dir / "context.txt").write_text(context, encoding="utf-8")
