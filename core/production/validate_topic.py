import os

from utils.logger import log
from exceptions.validation import ValidationError


REQUIRED_FILES = [
    "topic.yaml",
]

def run(topic: str) -> None:
    """
    Validates that topic structure and required files exist.
    Raises ValidationError on failure.
    """
    log(f"📁 Validating topic structure | Topic={topic}")
    log(f"📁 Checking required files: {', '.join(REQUIRED_FILES)}")

    topic_dir = os.path.join("data", topic)
    if not os.path.isdir(topic_dir):
        raise ValidationError(f"Topic folder not found: {topic_dir}")

    if not topic.strip():
        raise ValidationError("Topic name is empty")

    for filename in REQUIRED_FILES:
        path = os.path.join(topic_dir, filename)
        if not os.path.exists(path):
            raise ValidationError(f"Missing required file: {path}")

    log(f"✅ Topic structure valid | Topic={topic}")