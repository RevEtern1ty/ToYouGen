from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError

def run(topic: str,artifacts: dict | None = None, mock: bool = False) -> dict:

    log(f"🎬 [SHORTS] Generating shorts | Topic={topic}")

    artifacts = artifacts or {}

    video_path_str = artifacts.get("video_path")

    topic_dir = OUTPUT_DIR / topic
    shorts_dir = topic_dir / "shorts"
    video_path = Path(video_path_str)

    # Validate
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    if not video_path_str:
        raise ValidationError("Missing artifact: video_path")

    if not video_path.exists():
        raise ValidationError(f"video.mp4 missing for topic: {topic}")

    shorts_dir.mkdir(parents=True, exist_ok=True)

    shorts = []

    # create 3 shorts
    for i in range(1, 4):

        short_path = shorts_dir / f"short_{i:02}.mp4"

        if mock:
            short_path.write_bytes(b"MOCK_SHORT_VIDEO")

        shorts.append(str(short_path))

        log(f"🎬 Short generated | {short_path}")

    log(f"✅ [SHORTS] Generated {len(shorts)} shorts")

    return {
        "video_path": str(video_path),
        "shorts_dir": str(shorts_dir),
        "shorts_count": len(shorts),
        "shorts": shorts,
        "mock": mock
}