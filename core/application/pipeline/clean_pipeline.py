from pathlib import Path
import shutil

from exceptions.validation import ValidationError
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.logging.logger import log


STEP_CLEAN_TARGETS = {
    "fact_check": ["facts.yaml"],
    "generate_text": ["script.txt"],
    "tts_generate": ["audio.mp3"],
    "generate_images": ["images"],
    "generate_video": ["video.mp4"],
    "generate_shorts": ["shorts"],
    "generate_metadata": ["metadata.json"],
    "generate_markdown": ["content.md"],
    "generate_pdf": ["output.pdf"],}


def remove_path(path: Path) -> bool:
    """
    Remove file or directory if it exists.
    Returns True if something was removed.
    """
    if not path.exists():
        return False

    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()

    return True


def clean_topic_output(topic: str) -> None:
    """
    Remove full output directory for a topic.
    """
    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        log(f"⚠ Nothing to clean for topic: {topic}")
        return

    shutil.rmtree(topic_dir)
    log(f"🧹 Cleaned full output for topic: {topic}")


def clean_step_output(topic: str, step_name: str) -> None:
    """
    Remove output artifacts for a specific pipeline step.
    """
    if step_name not in STEP_CLEAN_TARGETS:
        allowed = ", ".join(STEP_CLEAN_TARGETS.keys())
        raise ValidationError(
            f"Unknown step '{step_name}'. Allowed: {allowed}")

    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        log(f"⚠ Output directory does not exist for topic: {topic}")
        return

    removed_any = False

    for relative_name in STEP_CLEAN_TARGETS[step_name]:
        target = topic_dir / relative_name
        removed = remove_path(target)

        if removed:
            removed_any = True
            log(f"🗑 Removed: {target}")

    if not removed_any:
        log(f"⚠ Nothing to clean for step '{step_name}' in topic '{topic}'")
    else:
        log(f"🧹 Cleaned step '{step_name}' for topic '{topic}'")