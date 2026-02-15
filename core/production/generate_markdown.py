import os
from utils.logger import log


def run(topic: str, mock: bool = False) -> None:
    """
    Markdown generation step.
    Converts script.txt into a basic Markdown document.
    """
    log(f"📝 [MD] Generating markdown | Topic={topic} | Mock={mock}")

    try:
        input_path = os.path.join("output", topic, "script.txt")
        output_path = os.path.join("output", topic, "script.md")

        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script file: {input_path}")

        with open(input_path, "r", encoding="utf-8") as f:
            script = f.read().strip()

        if not script:
            raise ValueError("Script is empty, cannot generate markdown.")

        # Minimal Markdown structure
        markdown = f"""# {topic.title()}{script}"""

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(markdown)

        log(f"✅ [MD] Markdown saved | Path={output_path}")

    except Exception as e:
        log(f"❌ [MD] Markdown generation failed: {e}")
        raise