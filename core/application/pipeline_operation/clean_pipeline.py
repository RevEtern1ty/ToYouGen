"""Remove selected generated outputs while honoring project locks."""

from pathlib import Path
import shutil

from exceptions.validation import ValidationError
from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.lock_store import is_step_locked, is_artifact_locked,load_locks
from core.pipeline.artifacts import STEP_ARTIFACT_TARGETS


STEP_CLEAN_TARGETS = {
    step: list(targets)
    for step, targets in STEP_ARTIFACT_TARGETS.items()
}


def topic_output_dir(topic: str) -> Path:
    topic = validate_topic_id(topic)
    return ensure_within_root(OUTPUT_DIR / topic, OUTPUT_DIR)


def remove_path(topic:str,path: Path) -> dict:
    """
    Remove file or directory if it exists.
    Remove file or directory with respect to artifact locks.
    Returns True if something was removed.
    """

    result = {
        "removed_any": False,
        "fully_removed": False,}

    topic_dir = topic_output_dir(topic)
    path = ensure_within_root(path, topic_dir)

    if not path.exists():
        return result

    # if file just check lock
    if path.is_file():
        rel = path.relative_to(topic_dir).as_posix()

        if is_artifact_locked(topic, rel):
            log(f"[LOCKED] Skipping locked file: {rel}")
            return result

        path.unlink()
        result["removed_any"] = True
        result["fully_removed"] = not path.exists()
        return result

    # Directory case

    for file in path.rglob("*"):
        if not file.is_file():
            continue

        rel = file.relative_to(topic_dir).as_posix()

        if is_artifact_locked(topic, rel):
            log(f"[LOCKED] Skipping locked file inside dir: {rel}")
            continue

        file.unlink()
        result["removed_any"] = True

    # Try removing empty subdirectories from deepest to shallowest
    subdirs = sorted(
        [p for p in path.rglob("*") if p.is_dir()],
        key=lambda p: len(p.parts),
        reverse=True,
    )

    for subdir in subdirs:
        try:
            subdir.rmdir()
        except OSError:
            pass

    # Try removing the target directory itself
    try:
        path.rmdir()
    except OSError:
        pass

    result["fully_removed"] = not path.exists()
    return result


def clean_topic_output(topic: str,force: bool= False) -> None:
    """
    Remove full output directory for a topic.
        If force=False:
        respects locks and only removes unlocked artifacts.

        If force=True:
            deletes everything regardless of locks.

     """

    topic = validate_topic_id(topic)
    topic_dir = topic_output_dir(topic)

    if not topic_dir.exists():
        log(f"[WARN] Nothing to clean for topic: {topic}")
        return

    locks = load_locks(topic)

    if not force:
        if locks["topic"]:
            log(f"[LOCKED] Topic '{topic}' is locked -> skip full clean")
            return

        if locks["steps"] or locks["artifacts"]:
            log("Partial clean due to locks")
            log(f"   Steps: {locks['steps']}")
            log(f"   Artifacts: {locks['artifacts']}")

            for step_name in STEP_CLEAN_TARGETS.keys():
                clean_step_output(topic, step_name)

            return

    shutil.rmtree(topic_dir)
    log(f"[CLEAN] Cleaned full output for topic: {topic}")


def clean_step_output(topic: str, step_name: str) -> None:
    """
    Remove output artifacts for a specific pipeline step.
    Respects both step-level and artifact-level locks.
    """

    topic = validate_topic_id(topic)

    if is_step_locked(topic, step_name):
        log(f"[LOCKED] Step '{step_name}' is locked for topic '{topic}'")
        return


    if step_name not in STEP_CLEAN_TARGETS:
        allowed = ", ".join(STEP_CLEAN_TARGETS.keys())
        raise ValidationError(
            f"Unknown step '{step_name}'. Allowed: {allowed}")

    topic_dir = topic_output_dir(topic)

    if not topic_dir.exists():
        log(f"[WARN] Output directory does not exist for topic: {topic}")
        return

    removed_any = False

    for relative_name in STEP_CLEAN_TARGETS[step_name]:
        target = topic_dir / relative_name

        rel_path = Path(relative_name).as_posix()

        if is_artifact_locked(topic, rel_path):
            log(f"[LOCKED] Artifact locked, skipping: {rel_path}")
            continue

        removed = remove_path(topic,target)

        if removed["removed_any"]:
            removed_any = True

            if removed["fully_removed"]:
                log(f"[DELETE] Removed fully: {target}")
            else:
                log(f"[CLEAN] Removed partially (locked files preserved): {target}")

    if not removed_any:
        log(f"[WARN] Nothing to clean for step '{step_name}' in topic '{topic}'")
    else:
        log(f"[CLEAN] Cleaned step '{step_name}' for topic '{topic}'")
