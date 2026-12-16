"""Load topic summaries for the browser project list."""

from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TOPICS_FILE = PROJECT_ROOT / "topics.yaml"


def load_topics() -> list[dict[str, str]]:
    if not TOPICS_FILE.exists():
        return []

    raw = parse_topics_yaml(TOPICS_FILE.read_text(encoding="utf-8"))

    topics = []
    for topic_id, data in raw.items():
        topics.append(
            {
                "id": str(topic_id),
                "title": str(data.get("title", "")),
                "status": str(data.get("status", "")),
            }
        )

    return topics


def parse_topics_yaml(text: str) -> dict[str, dict[str, str]]:
    topics: dict[str, dict[str, str]] = {}
    current_topic: str | None = None

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not line.startswith((" ", "\t")) and stripped.endswith(":"):
            current_topic = normalize_scalar(stripped[:-1])
            topics[current_topic] = {}
            continue

        if current_topic and ":" in line:
            key, value = line.split(":", 1)
            topics[current_topic][key.strip()] = normalize_scalar(value)

    return topics


def normalize_scalar(value: str) -> str:
    return value.strip().strip("'\"")
