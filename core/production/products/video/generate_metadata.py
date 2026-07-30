from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import VIDEO_PATH
from core.pipeline.artifacts.validation import validate_artifact
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.validation import ValidationError

VIDEO_PRODUCT_METADATA_SCHEMA_VERSION = 1


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    """Generate YouTube-style metadata for the produced video."""
    log(f"[META] Generating video metadata | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    script_path_value = artifacts.get("script_path")
    video_path_value = artifacts.get("video_path")
    if not script_path_value:
        raise ValidationError("script_path artifact missing")
    if not video_path_value:
        raise ValidationError("video_path artifact missing")

    script_path = Path(script_path_value)
    video_path = Path(video_path_value)
    if not script_path.exists() or not script_path.is_file():
        raise ValidationError(f"script file not found: {script_path}")
    if not video_path.exists() or not video_path.is_file():
        raise ValidationError(f"video file not found: {video_path}")
    if video_path.stat().st_size <= 0:
        raise ValidationError(f"video file is empty: {video_path}")
    validate_artifact(VIDEO_PATH, video_path)

    script = script_path.read_text(encoding="utf-8").strip()
    if not script:
        raise ValidationError("script file is empty")

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)
    meta_path = topic_dir / "metadata.json"

    title = topic.replace("_", " ").title()
    lines = script.splitlines()
    metadata = {
        "schema_version": VIDEO_PRODUCT_METADATA_SCHEMA_VERSION,
        "topic": topic,
        "title": title,
        "description": " ".join(lines[:3]),
        "tags": [topic, "history", "documentary"],
        "line_count": len(lines),
        "script_sha256": calculate_file_sha256(script_path),
        "video_sha256": calculate_file_sha256(video_path),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    atomic_write_json(meta_path, metadata)
    log(f"[OK] Video metadata generated | Path={meta_path}")

    return {
        "metadata_path": str(meta_path),
        "title": metadata["title"],
        "tags_count": len(metadata["tags"]),
    }
