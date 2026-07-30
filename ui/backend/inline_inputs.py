from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import ensure_within_root
from core.pipeline.artifacts.artifacts import artifact_path
from ui.backend.command_runner import PROJECT_ROOT
from ui.backend.validation import (
    ValidationError,
    validate_editable_artifact_key,
    validate_prompt_purpose,
    validate_topic_name,
)


INLINE_INPUT_DIR = PROJECT_ROOT / "output" / ".ui_inputs"
MAX_INLINE_INPUT_CHARS = 500_000


def write_prompt_inline_input(topic: str, purpose: str, content: str) -> str:
    topic = validate_topic_name(topic)
    purpose = validate_prompt_purpose(purpose)
    return _write_inline_input(
        topic,
        f"prompt_{purpose}",
        ".txt",
        content,
    )


def write_artifact_inline_input(topic: str, artifact_key: str, content: str) -> str:
    topic = validate_topic_name(topic)
    artifact_key = validate_editable_artifact_key(artifact_key)
    suffix = Path(artifact_path(artifact_key)).suffix or ".txt"
    return _write_inline_input(
        topic,
        f"artifact_{artifact_key}",
        suffix,
        content,
    )


def _write_inline_input(
    topic: str,
    label: str,
    suffix: str,
    content: str,
) -> str:
    text = _validate_content(content)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = f"{timestamp}_{label}_{uuid4().hex[:8]}{suffix}"
    topic_dir = ensure_within_root(INLINE_INPUT_DIR / topic, INLINE_INPUT_DIR)
    path = ensure_within_root(topic_dir / filename, INLINE_INPUT_DIR)
    atomic_write_text(path, text)
    return path.relative_to(PROJECT_ROOT).as_posix()


def _validate_content(content: str) -> str:
    if not isinstance(content, str):
        raise ValidationError("Editor content must be text.")
    if not content.strip():
        raise ValidationError("Editor content is empty.")
    if len(content) > MAX_INLINE_INPUT_CHARS:
        raise ValidationError(
            f"Editor content is too large; limit is {MAX_INLINE_INPUT_CHARS} characters."
        )
    return content
