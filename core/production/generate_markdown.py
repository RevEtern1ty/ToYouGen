import os

from utils.logger import log
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError


def run(topic: str, mock: bool = False) -> None:
    """
    Markdown generation step.
    Converts script.txt into a basic Markdown document.
    """
    log(f"📝 [MD] Generating markdown | Topic={topic} | Mock={mock}")

    # Validate topic name
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    output_dir = os.path.join("output", topic)
    script_path = os.path.join(output_dir, "script.txt")
    markdown_path = os.path.join(output_dir, "script.md")

    # Validate input file existence
    if not os.path.exists(script_path):
        raise ValidationError(f"Missing script.txt for topic: {topic}")

    # Read script content
    with open(script_path, "r", encoding="utf-8") as f:
        script_text = f.read().strip()

    if not script_text:
        raise ValidationError("Script file is empty, cannot generate markdown")

    # Build markdown content
    markdown = build_markdown(topic, script_text)

    # Write markdown output
    try:
        with open(markdown_path, "w", encoding="utf-8") as f:
            f.write(markdown)
    except OSError as e:
        raise GenerationError(f"Failed to write markdown file: {e}")

    log(f"✅ [MD] Markdown generated | Path={markdown_path}")


def build_markdown(topic: str, script: str) -> str:
    """
    Builds structured Markdown from raw script text.
    Separated for testability and future formatting extensions.
    """
    lines = [line.strip() for line in script.splitlines() if line.strip()]

    body = "\n\n".join(lines)

    return f"""# {topic.replace('_', ' ').title()}{body}"""
