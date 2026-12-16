"""Format the final script as a Markdown document."""

from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
) -> dict:
    """Convert the current script.txt into the canonical Markdown document."""
    log(f"[MD] Generating markdown | Topic={topic} | Mock={mock}")

    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    artifacts = artifacts or {}
    topic_dir = OUTPUT_DIR / topic
    script_path = Path(artifacts.get("script_path") or topic_dir / "script.txt")
    markdown_path = topic_dir / "script.md"
    if not script_path.exists() or not script_path.is_file():
        raise ValidationError(f"Missing script.txt for topic: {topic}")
    _validate_canonical_script_validation(topic_dir, script_path)

    script_text = script_path.read_text(encoding="utf-8").strip()
    if not script_text:
        raise ValidationError("Script file is empty, cannot generate markdown")

    markdown = build_markdown(topic, script_text)
    atomic_write_text(markdown_path, markdown)
    log(f"[OK] Markdown generated | Path={markdown_path}")

    return {
        "input_script": str(script_path),
        "markdown_path": str(markdown_path),
        "lines": len(script_text.splitlines()),
        "mock": mock,
    }


def build_markdown(topic: str, script: str) -> str:
    """Build canonical Markdown from non-empty script lines."""
    lines = [line.strip() for line in script.splitlines() if line.strip()]
    body = "\n\n".join(lines)
    return f"# {topic.replace('_', ' ').title()}\n\n{body}\n"


def _validate_canonical_script_validation(topic_dir: Path, script_path: Path) -> None:
    if script_path.resolve() != (topic_dir / "script.txt").resolve():
        return

    from core.pipeline.artifacts.artifacts import SCRIPT_VALIDATION_PATH
    from core.pipeline.artifacts.validation import validate_artifact

    validate_artifact(SCRIPT_VALIDATION_PATH, topic_dir / "script_validation.json")
