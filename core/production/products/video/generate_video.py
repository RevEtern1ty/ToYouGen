import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import AUDIO_META_PATH, IMAGES_DIR
from core.pipeline.artifacts.validation import validate_artifact
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError

VIDEO_METADATA_SCHEMA_VERSION = 1


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    log(f"[VIDEO] Generating video | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    topic_dir = OUTPUT_DIR / topic
    audio_path_value = artifacts.get("audio_path")
    audio_metadata_value = artifacts.get("audio_meta_path")
    images_dir_value = artifacts.get("images_dir")
    if not audio_path_value:
        raise ValidationError("audio_path artifact missing")
    if not images_dir_value:
        raise ValidationError("images_dir artifact missing")

    audio_path = Path(audio_path_value)
    images_dir = Path(images_dir_value)
    video_path = topic_dir / "video.mp4"
    metadata_path = topic_dir / "video.json"

    if not audio_path.exists() or not audio_path.is_file():
        raise ValidationError(f"audio.mp3 missing for topic: {topic}")
    if audio_path.stat().st_size <= 0:
        raise ValidationError(f"audio.mp3 is empty for topic: {topic}")
    if not images_dir.exists() or not images_dir.is_dir():
        raise ValidationError(f"images folder missing for topic: {topic}")

    if not mock:
        raise GenerationError("Real video generation is not implemented")

    audio_metadata_path = (
        Path(audio_metadata_value) if audio_metadata_value else topic_dir / "audio.json"
    )
    validate_artifact(AUDIO_META_PATH, audio_metadata_path)
    validate_artifact(IMAGES_DIR, images_dir)

    image_metadata_path = images_dir / "image.json"

    topic_dir.mkdir(parents=True, exist_ok=True)
    video_data = b"MOCK_VIDEO_DATA"
    metadata = {
        "schema_version": VIDEO_METADATA_SCHEMA_VERSION,
        "audio_sha256": calculate_file_sha256(audio_path),
        "image_manifest_sha256": calculate_file_sha256(image_metadata_path),
        "video_sha256": hashlib.sha256(video_data).hexdigest(),
        "size_bytes": len(video_data),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    metadata_payload = json.dumps(metadata, indent=2, ensure_ascii=False)
    atomic_publish_files(
        {
            video_path: lambda path: path.write_bytes(video_data),
            metadata_path: lambda path: path.write_text(
                metadata_payload,
                encoding="utf-8",
            ),
        }
    )

    log(f"[OK] Video generated | Path={video_path}")
    return {
        "video_path": str(video_path),
        "video_meta_path": str(metadata_path),
        "audio_path": str(audio_path),
        "images_dir": str(images_dir),
        "mock": mock,
    }
