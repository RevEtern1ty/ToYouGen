import json
from utils.logger import log
from core.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError


def run(topic: str, mock: bool = False) -> dict:

    log(f"🧠 [META] Generating metadata | Topic={topic}")

    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"
    meta_path = topic_dir / "metadata.json"

    if not script_path.exists():
        raise ValidationError("script.txt missing")

    title = topic.replace("_", " ").title()

    metadata = {
        "title": title,
        "description": f"Documentary about {title}",
        "tags": [topic, "history", "documentary"],
    }

    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    log(f"✅ [META] Metadata generated")

    return {
        "metadata_path": str(meta_path)
    }