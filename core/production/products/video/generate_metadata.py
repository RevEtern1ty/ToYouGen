import json
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    """
        Generate YouTube-style metadata for the produced video.

    """

    log(f"🧠 [META] Generating metadata | Topic={topic}")

    artifacts = artifacts or {}

    script_path = artifacts.get("script_path")

    if not script_path:
        raise ValidationError("script_path artifact missing")

    script_path = Path(script_path)

    if not script_path.exists():
        raise ValidationError(f"script file not found: {script_path}")

    script = script_path.read_text(encoding="utf-8").strip()

    if not script:
        raise ValidationError("script file is empty")

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)

    meta_path = topic_dir / "metadata.json"

    title = topic.replace("_", " ").title()

    lines = script.splitlines()

    description = (
        " ".join(lines[:3]) if lines else f"Documentary about {title}")

    metadata = {
        "title": title,
        "description": description,
        "tags": [
            topic,
            "history",
            "documentary",],
        "line_count": len(lines),
        "mock": mock,}

    meta_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",)

    log(f"✅ [META] Metadata generated | Path={meta_path}")

    return {
        "metadata_path": str(meta_path),
        "title": metadata["title"],
        "tags_count": len(metadata["tags"]),}