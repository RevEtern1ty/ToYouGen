from pathlib import Path
import shutil

from exceptions.validation import ValidationError
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.lock_store import is_step_locked, is_artifact_locked,load_locks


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


def remove_path(topic:str,path: Path) -> bool:
    """
    Remove file or directory if it exists.
    Returns True if something was removed.
    """
    if not path.exists():
        return False

    # if file just check lock
    if path.is_file():
        rel = path.relative_to(OUTPUT_DIR / topic).as_posix()

        if is_artifact_locked(topic, rel):
            log(f"🔒 Skipping locked file: {rel}")
            return False

        path.unlink()
        return True

    # if directory check all inside
    removed_any = False

    for file in path.rglob("*"):
        if file.is_file():
            rel = file.relative_to(OUTPUT_DIR / topic).as_posix()

            if is_artifact_locked(topic, rel):
                log(f"🔒 Skipping locked file inside dir: {rel}")
                continue

            file.unlink()
            removed_any = True

    # clean empty
    try:
        path.rmdir()
    except Exception:
        pass

    return removed_any


def clean_topic_output(topic: str,force: bool= False) -> None:
    """
    Remove full output directory for a topic.
        If force=False:
        respects locks and only removes unlocked artifacts.

        If force=True:
            deletes everything regardless of locks.

     """

    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        log(f"⚠ Nothing to clean for topic: {topic}")
        return

    locks = load_locks(topic)

    if not force:
        if locks["topic"]:
            log(f"🔒 Topic '{topic}' is locked → skip full clean")
            return

        if locks["steps"] or locks["artifacts"]:
            log("Partial clean due to locks")
            log(f"   Steps: {locks['steps']}")
            log(f"   Artifacts: {locks['artifacts']}")

            for step_name in STEP_CLEAN_TARGETS.keys():
                clean_step_output(topic, step_name)

            return

    shutil.rmtree(topic_dir)
    log(f"🧹 Cleaned full output for topic: {topic}")


def clean_step_output(topic: str, step_name: str) -> None:
    """
    Remove output artifacts for a specific pipeline step.
    Respects both step-level and artifact-level locks.
    """

    if is_step_locked(topic, step_name):
        log(f"🔒 Step '{step_name}' is locked for topic '{topic}'")
        return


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

        rel_path = Path(relative_name).as_posix()

        if is_artifact_locked(topic, rel_path):
            log(f"🔒 Artifact locked, skipping: {rel_path}")
            continue

        removed = remove_path(topic,target)

        if removed:
            removed_any = True
            log(f"🗑 Removed: {target}")

    if not removed_any:
        log(f"⚠ Nothing to clean for step '{step_name}' in topic '{topic}'")
    else:
        log(f"🧹 Cleaned step '{step_name}' for topic '{topic}'")