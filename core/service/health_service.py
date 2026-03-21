from pathlib import Path
from core.storage.paths import OUTPUT_DIR
from core.utils.logger import log


def check_topic_health(topic: str) -> dict:
    topic_dir = OUTPUT_DIR / topic

    result = {
        "topic": topic,
        "exists": topic_dir.exists(),
        "issues": [],
    }

    if not topic_dir.exists():
        result["issues"].append("Topic output directory missing")
        return result

    checks = {
        "script_path": topic_dir / "script.txt",
        "audio_path": topic_dir / "audio.mp3",
        "images_dir": topic_dir / "images",
        "video_path": topic_dir / "video.mp4",
    }

    for key, path in checks.items():
        if not path.exists():
            result["issues"].append(f"Missing: {key}")

    return result


def print_health(topic: str) -> None:
    data = check_topic_health(topic)

    log(f"🩺 Health check | {topic}")

    if not data["exists"]:
        log("❌ Topic folder does not exist")
        return

    if not data["issues"]:
        log("✅ All good")
        return

    log("⚠ Issues found:")
    for issue in data["issues"]:
        log(f"  - {issue}")