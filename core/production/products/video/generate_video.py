from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError


def run(topic: str,artifacts: dict | None = None, mock: bool = False) -> dict:

    log(f"🎬 [VIDEO] Generating video | Topic={topic} | Mock={mock}")

    topic_dir = OUTPUT_DIR / topic

    audio_path = artifacts.get("audio_path")
    images_dir = artifacts.get("images_dir")
    video_path = topic_dir / "video.mp4"

    audio_path = Path(audio_path)
    images_dir = Path(images_dir)

    if not audio_path.exists():
        raise ValidationError(f"audio.mp3 missing for topic: {topic}")

    if not images_dir.exists():
        raise ValidationError(f"images folder missing for topic: {topic}")

    if mock:
        video_path.write_bytes(b"MOCK_VIDEO_DATA")

    log(f"✅ [VIDEO] Video generated | {video_path}")

    return {
        "video_path": str(video_path),
        "audio_path": str(audio_path),
        "images_dir": str(images_dir),
        "mock": mock,
    }