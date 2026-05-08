from pathlib import Path

from core.pipeline.artifacts import (FACTS_PATH,OUTLINE_PATH,SCENES_PATH,SCENE_SCRIPTS_PATH,SCRIPT_PATH,SCRIPT_VALIDATION_PATH,CLAIMS_PATH,SCRIPT_FACT_REPORT_PATH,MARKDOWN_PATH,PDF_PATH,AUDIO_PATH,
                                     AUDIO_META_PATH,IMAGES_DIR,VIDEO_PATH,SHORTS_DIR,METADATA_PATH,)

def has_files(directory: Path, patterns: tuple[str, ...]) -> bool:
    """
    Return True if directory contains at least one matching file.
    """

    if not directory.exists() or not directory.is_dir():
        return False

    for pattern in patterns:
        if any(directory.glob(pattern)):
            return True

    return False


def discover_artifacts(topic_dir: Path) -> dict[str, str]:
    """
    Rebuild known pipeline artifacts from existing files on disk.
    This allows step auto-skip across separate pipeline runs.
    """

    artifacts: dict[str, str] = {}

    known_files = {
        FACTS_PATH: "facts.yaml",
        OUTLINE_PATH: "outline.json",
        SCENES_PATH: "scenes.json",
        SCENE_SCRIPTS_PATH: "scene_scripts.json",
        SCRIPT_PATH: "script.txt",
        SCRIPT_VALIDATION_PATH: "script_validation.json",
        CLAIMS_PATH: "claims.json",
        SCRIPT_FACT_REPORT_PATH: "script_fact_report.json",
        MARKDOWN_PATH: "content.md",
        PDF_PATH: "output.pdf",
        AUDIO_PATH: "audio.mp3",
        AUDIO_META_PATH: "audio.json",
        VIDEO_PATH: "video.mp4",
        METADATA_PATH: "metadata.json",}

    for artifact_key, file_name in known_files.items():
        path = topic_dir / file_name

        if path.exists() and path.is_file() and path.stat().st_size > 0:
            artifacts[artifact_key] = str(path)

    images_dir = topic_dir / "images"

    if has_files(images_dir, ("*.png", "*.jpg", "*.jpeg", "*.webp")):
        artifacts[IMAGES_DIR] = str(images_dir)

    shorts_dir = topic_dir / "shorts"

    if has_files(shorts_dir, ("*.mp4", "*.mov", "*.mkv")):
        artifacts[SHORTS_DIR] = str(shorts_dir)

    return artifacts
