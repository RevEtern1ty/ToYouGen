import re
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.script_integrity import calculate_script_sha256
from exceptions.validation import ValidationError

MIN_SCRIPT_CHARS = 20
PLACEHOLDER_PATTERNS = (
    re.compile(r"\bTODO\b", re.IGNORECASE),
    re.compile(r"\bFIXME\b", re.IGNORECASE),
    re.compile(r"\[INSERT\]", re.IGNORECASE),
    re.compile(r"\[TODO\]", re.IGNORECASE),
)
AI_LANGUAGE_MODEL_PHRASE = "As an AI language model"


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    """
    Validate script.txt before downstream asset generation.
    """
    log(f"[SCRIPT] Validating script | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    context = context or {}

    script_path = artifacts.get("script_path")
    if not script_path:
        raise ValidationError("script_path artifact missing")

    script_path = Path(script_path)
    if not script_path.exists():
        raise ValidationError(f"script file not found: {script_path}")

    if not script_path.is_file():
        raise ValidationError(f"script_path is not a file: {script_path}")

    script = script_path.read_text(encoding="utf-8")
    script_text = script.strip()

    if not script_text:
        raise ValidationError("script file is empty")

    for pattern in PLACEHOLDER_PATTERNS:
        match = pattern.search(script_text)
        if match:
            raise ValidationError(
                f"script contains disallowed placeholder: {match.group(0)}")

    if AI_LANGUAGE_MODEL_PHRASE.lower() in script_text.lower():
        raise ValidationError(
            f"script contains disallowed phrase: {AI_LANGUAGE_MODEL_PHRASE}")

    if len(script_text) < MIN_SCRIPT_CHARS:
        raise ValidationError(
            f"script is too short: {len(script_text)} chars "
            f"(minimum {MIN_SCRIPT_CHARS})")

    output_dir = _context_path(context, "output_dir", OUTPUT_DIR)
    topic_dir = output_dir / topic
    topic_dir.mkdir(parents=True, exist_ok=True)
    validation_path = topic_dir / "script_validation.json"

    validation = {
        "valid": True,
        "script_path": str(script_path),
        "script_sha256": calculate_script_sha256(script_path),
        "char_count": len(script_text),
        "word_count": len(script_text.split()),
        "line_count": len([line for line in script.splitlines() if line.strip()]),
        "min_script_chars": MIN_SCRIPT_CHARS,
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    if context:
        validation["context_keys"] = sorted(context.keys())

    atomic_write_json(validation_path, validation)

    log(f"[SCRIPT] Validation passed | Path={validation_path}")

    return {"script_validation_path": str(validation_path)}


def _context_path(context: dict, key: str, default: Path) -> Path:
    value = context.get(key)
    return Path(value) if value else default
