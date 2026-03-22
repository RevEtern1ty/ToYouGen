from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError

def run(topic: str, mock: bool = False) -> dict:
    """
    Markdown generation step.
    Converts script.txt into a basic Markdown document.
    """
    log(f"📝 [MD] Generating markdown | Topic={topic} | Mock={mock}")

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"
    markdown_path = topic_dir / "script.md"

    # Validate topic name
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Validate input file existence
    if not script_path.exists():
        raise ValidationError(f"Missing script.txt for topic: {topic}")

    # Read script content
    script_text = script_path.read_text(encoding="utf-8").strip()

    if not script_text:
        raise ValidationError("Script file is empty, cannot generate markdown")

    # Build markdown content
    markdown = build_markdown(topic, script_text)

    # Save markdown
    markdown_path.write_text(markdown, encoding="utf-8")

    log(f"✅ [MD] Markdown generated | Path={markdown_path}")

    return {
        "input_script": str(script_path),
        "markdown_path": str(markdown_path),
        "lines": len(script_text.splitlines()),
        "mock": mock,}


def build_markdown(topic: str, script: str) -> str:
    """
    Builds structured Markdown from raw script text.
    Separated for testability and future formatting extensions.
    """
    lines = [line.strip() for line in script.splitlines() if line.strip()]

    body = "\n\n".join(lines)

    return f"""# {topic.replace('_', ' ').title()}{body}"""
