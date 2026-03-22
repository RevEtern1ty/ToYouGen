from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR
from exceptions.validation import ValidationError

# Files that must exist in data/<topic> for pipeline to run
REQUIRED_FILES = [
    "topic.yaml",
    "context.txt",
    "config.yaml",
]

def run(topic: str,artifacts: dict | None = None, mock: bool = False) -> dict:
    """
    Validates that topic structure and required files exist.
    Raises ValidationError on failure.
    """
    log(f"📁 Validating topic structure | Topic={topic}")

    artifacts = artifacts or {}

    topic_dir = DATA_DIR / topic

    # Validate topic name
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Validate topic directory existence
    if not topic_dir.exists():
        raise ValidationError(f"Topic folder not found: {topic_dir}")

    log(f"📄 Checking required files: {', '.join(REQUIRED_FILES)}")

    # Validate required files
    validated_files: list[str] = []
    for filename in REQUIRED_FILES:
        path = topic_dir / filename
        if not path.exists():
            raise ValidationError(f"Missing required file: {path}")
        validated_files.append(str(path))

    log(f"✅ Topic structure valid | Topic={topic}")

    # Artifacts returned to pipeline
    return {
        "topic": topic,
        "topic_dir": str(topic_dir),
        "required_files": list(REQUIRED_FILES),
        "validated_files": validated_files,
        "mock": mock,}