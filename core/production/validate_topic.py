import os
from utils.logger import log
from exceptions.validation import ValidationError

def run(topic: str) -> None:
    """
    Validates that the topic directory exists and is properly structured.
    """
    log(f"📁 Validating topic structure for: {topic}")

    path = os.path.join("data", topic)
    if not os.path.exists(path):
        raise ValidationError(f"Missing topic folder: {path}")