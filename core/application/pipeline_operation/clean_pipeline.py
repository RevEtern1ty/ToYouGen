from pathlib import Path
import shutil

from exceptions.validation import ValidationError
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.lock_store import is_step_locked, is_artifact_locked,load_locks


STEP_CLEAN_TARGETS = {
    "fact_check": ["facts.yaml"],
    "generate_outline": ["outline.json", "text_generation/outline_candidates", "text_generation/outline_selected.json"],
    "generate_scenes": ["scenes.json", "text_generation/scene_plan_candidates", "text_generation/scenes_selected.json"],
    "generate_scene_scripts": ["scene_scripts.json", "text_generation/scene_script_candidates", "text_generation/scene_scripts_selected.json"],
    "assemble_script": ["script.txt"],
    "generate_text": ["script.txt"],
    "validate_script": ["script_validation.json"],
    "fact_check_script": ["claims.json", "script_fact_report.json"],
    "tts_generate": ["audio.mp3"],
    "generate_images": ["images"],
    "generate_video": ["video.mp4"],
    "generate_shorts": ["shorts"],
    "generate_metadata": ["metadata.json"],
    "generate_markdown": ["content.md"],
    "generate_pdf": ["output.pdf"],}


def remove_path(topic:str,path: Path) -> dict:
    """
    Remove file or directory if it exists.
    Remove file or directory with respect to artifact locks.
    Returns True if something was removed.
    """

    result = {
        "removed_any": False,
        "fully_removed": False,}

    if not path.exists():
        return result

    topic_dir = OUTPUT_DIR / topic

    # if file just check lock
    if path.is_file():
        rel = path.relative_to(topic_dir).as_posix()

        if is_artifact_locked(topic, rel):
            log(f"🔒 Skipping locked file: {rel}")
            return result

        path.unlink()
        result["removed_any"] = True
        result["fully_removed"] = not path.exists()
        return result

    # Directory case

    for file in path.rglob("*"):
        if not file.is_file():
            continue

        rel = file.relative_to(OUTPUT_DIR / topic).as_posix()

        if is_artifact_locked(topic, rel):
            log(f"🔒 Skipping locked file inside dir: {rel}")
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

        if removed["removed_any"]:
            removed_any = True

            if removed["fully_removed"]:
                log(f"🗑 Removed fully: {target}")
            else:
                log(f"🧹 Removed partially (locked files preserved): {target}")

    if not removed_any:
        log(f"⚠ Nothing to clean for step '{step_name}' in topic '{topic}'")
    else:
        log(f"🧹 Cleaned step '{step_name}' for topic '{topic}'")
