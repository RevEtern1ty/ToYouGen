import json
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import VIDEO_PATH
from core.pipeline.artifacts.validation import validate_artifact
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.validation import ValidationError


CUE_DURATION_SECONDS = 4


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    """Generate a deterministic SRT subtitle track from the final script."""

    log(f"[SUBTITLES] Generating subtitles | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    script_path_value = artifacts.get("script_path")
    video_path_value = artifacts.get("video_path")
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")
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

    script_lines = _subtitle_lines(script_path)
    if not script_lines:
        raise ValidationError("script file is empty")
    validate_artifact(VIDEO_PATH, video_path)

    topic_dir = OUTPUT_DIR / topic
    subtitles_path = topic_dir / "subtitles.srt"
    metadata_path = topic_dir / "subtitles.json"
    subtitles_text = _build_srt(script_lines)
    metadata = {
        "topic": topic,
        "cue_count": len(script_lines),
        "script_sha256": calculate_file_sha256(script_path),
        "video_sha256": calculate_file_sha256(video_path),
        "subtitles_sha256": _sha256_text(subtitles_text),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    metadata_payload = json.dumps(metadata, indent=2, ensure_ascii=False)

    atomic_publish_files(
        {
            subtitles_path: lambda path: path.write_text(
                subtitles_text,
                encoding="utf-8",
                newline="\n",
            ),
            metadata_path: lambda path: path.write_text(
                metadata_payload,
                encoding="utf-8",
            ),
        }
    )

    log(f"[OK] Subtitles generated | Path={subtitles_path}")
    return {
        "script_path": str(script_path),
        "video_path": str(video_path),
        "subtitles_path": str(subtitles_path),
        "subtitles_meta_path": str(metadata_path),
        "cue_count": len(script_lines),
        "mock": mock,
    }


def _subtitle_lines(script_path: Path) -> list[str]:
    lines = []
    for raw_line in script_path.read_text(encoding="utf-8").splitlines():
        line = " ".join(raw_line.strip().split())
        if line:
            lines.append(line)
    return lines


def _build_srt(lines: list[str]) -> str:
    blocks = []
    for index, line in enumerate(lines, start=1):
        start = (index - 1) * CUE_DURATION_SECONDS
        end = index * CUE_DURATION_SECONDS
        blocks.append(
            "\n".join(
                [
                    str(index),
                    f"{_format_srt_time(start)} --> {_format_srt_time(end)}",
                    line,
                ]
            )
        )
    return "\n\n".join(blocks) + "\n"


def _format_srt_time(total_seconds: int) -> str:
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    return f"{hours:02}:{minutes:02}:{seconds:02},000"


def _sha256_text(value: str) -> str:
    from hashlib import sha256

    return sha256(value.encode("utf-8")).hexdigest()
