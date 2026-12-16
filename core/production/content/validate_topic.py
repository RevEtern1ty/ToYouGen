"""Verify that the topic inputs are usable before generation starts."""

from core.application.topic.validation import (
    REQUIRED_TOPIC_FILES,
    validate_topic_input,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR

# Files that must exist in data/<topic> for pipeline to run
REQUIRED_FILES = list(REQUIRED_TOPIC_FILES)

def run(topic: str,artifacts: dict | None = None, mock: bool = False) -> dict:
    """
    Validates that topic structure and required files exist.
    Raises ValidationError on failure.
    """
    log(f"[TOPIC] Validating topic structure | Topic={topic}")

    topic_dir = DATA_DIR / topic

    log(f"[CHECK] Required files: {', '.join(REQUIRED_FILES)}")

    result = validate_topic_input(topic, topic_dir)

    log(f"[OK] Topic structure valid | Topic={topic}")

    return {**result, "mock": mock}
