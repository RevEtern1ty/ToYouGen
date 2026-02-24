from  utils.logger import log
from core.paths import DATA_DIR
from exceptions.validation import ValidationError


REQUIRED_FILES = [
    "topic.yaml",
    "context.txt",
    "config.yaml",
]

def run(topic: str) -> dict:
    """
    Validates that topic structure and required files exist.
    Raises ValidationError on failure.
    """
    log(f"📁 Validating topic structure | Topic={topic}")

    topic_dir = DATA_DIR / topic

    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    if not topic_dir.exists():
        raise ValidationError(f"Topic folder not found: {topic_dir}")

    log(f"📄 Checking required files: {', '.join(REQUIRED_FILES)}")

    validated = []
    for filename in REQUIRED_FILES:
        path = topic_dir / filename
        if not path.exists():
            raise ValidationError(f"Missing required file: {path}")
        validated.append(str(path))

    log(f"✅ Topic structure valid | Topic={topic}")

    return {
        "topic_dir": str(topic_dir),
        "required_files": REQUIRED_FILES,
        "validated_files": validated,}