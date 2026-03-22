from pathlib import Path

import yaml

from core.infrastructure.external.openai_client import generate_script
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

def run(topic: str,artifacts: dict | None = None, mock: bool = False)->  dict:
    """
    Main entry point for script generation logic.
    Generates a script using validated facts from facts.yaml
    and saves the output to output/{topic}/script.txt
    """
    log(f"🖋️ [TEXT] Generating script | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}

    # Resolve input artifact
    facts_path = artifacts.get("facts_path")

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"

    # Ensure output directory exists
    topic_dir.mkdir(parents=True, exist_ok=True)

    # Validate artifact input
    if not facts_path:
        raise ValidationError("facts_path artifact missing")

    facts_path = Path(facts_path)

    # Validate topic input
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Validate facts existence
    if not facts_path.exists():
        raise ValidationError(f"facts file not found: {facts_path}")


   # Loading & Validation facts
    facts = yaml.safe_load(open(facts_path, "r", encoding="utf-8"))
    if not isinstance(facts, list):
        raise ValidationError("facts.yaml must contain a list")

    # Extract verified fact texts
    verified_facts = [
        fact["text"]
        for fact in facts
        if isinstance(fact, dict)
        and fact.get("verified") is True
        and fact.get("text")]

    if not verified_facts:
        raise ValidationError("No verified facts found")

    #Generate script
    script = (
        "\n".join(f"Scene {i + 1}: {text}" for i, text in enumerate(verified_facts))
        if mock
        else generate_script(verified_facts))

    if not script or not script.strip():
        raise GenerationError("Generated script is empty")


    #Save result
    script_path.write_text(script, encoding="utf-8")

    log(f"✅ [TEXT] Script generated | Path={script_path} | Lines={len(script.splitlines())}")

    return {
        "facts_path": str(facts_path),
        "script_path": str(script_path),
        "script_lines": len(script.splitlines()),
        "facts_used": len(verified_facts),
        "mock": mock,}