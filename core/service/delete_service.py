import shutil
from pathlib import Path
from core.storage.paths import OUTPUT_DIR
from core.utils.logger import log
from exceptions.validation import ValidationError


def delete_topic(topic: str) -> None:
    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        raise ValidationError(f"Topic not found: {topic}")

    shutil.rmtree(topic_dir)

    log(f"🗑 Deleted topic output: {topic}")