import hashlib
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_bytes,
    atomic_write_json,
)
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import VIDEO_PATH
from core.pipeline.artifacts.validation import validate_artifact
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError

SHORTS_METADATA_SCHEMA_VERSION = 1


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    log(f"[SHORTS] Generating shorts | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    video_path_value = artifacts.get("video_path")
    topic_dir = OUTPUT_DIR / topic
    shorts_dir = topic_dir / "shorts"

    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")
    if not video_path_value:
        raise ValidationError("video_path artifact missing")

    video_path = Path(video_path_value)
    if not video_path.exists() or not video_path.is_file():
        raise ValidationError(f"video.mp4 missing for topic: {topic}")
    if video_path.stat().st_size <= 0:
        raise ValidationError(f"video.mp4 is empty for topic: {topic}")
    if not mock:
        raise GenerationError("Real shorts generation is not implemented")
    validate_artifact(VIDEO_PATH, video_path)

    shorts: list[str] = []
    manifest: list[dict] = []

    def build_shorts(staging_dir: Path) -> None:
        for index in range(1, 4):
            name = f"short_{index:02}.mp4"
            short_data = b"MOCK_SHORT_VIDEO"
            atomic_write_bytes(staging_dir / name, short_data)
            shorts.append(str(shorts_dir / name))
            manifest.append(
                {
                    "name": name,
                    "size_bytes": len(short_data),
                    "sha256": hashlib.sha256(short_data).hexdigest(),
                }
            )

        atomic_write_json(
            staging_dir / "shorts.json",
            {
                "schema_version": SHORTS_METADATA_SCHEMA_VERSION,
                "count": len(manifest),
                "video_sha256": calculate_file_sha256(video_path),
                "files": manifest,
                "mock": mock,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    atomic_publish_directory(shorts_dir, build_shorts)
    log(f"[OK] Generated {len(shorts)} shorts | Path={shorts_dir}")

    return {
        "video_path": str(video_path),
        "shorts_dir": str(shorts_dir),
        "shorts_meta_path": str(shorts_dir / "shorts.json"),
        "shorts_count": len(shorts),
        "shorts": shorts,
        "mock": mock,
    }
