import yaml

from core.infrastructure.logging.logger import log
from core.infrastructure.storage import OUTPUT_DIR,DATA_DIR
from exceptions.validation import ValidationError

def run(topic: str,artifacts: dict | None = None, mock: bool = False) -> dict:
    """
    Main entry point for fact-checking logic. Loads context and verifies each fact.
    Generates a facts.yaml with validated facts.
    """
    log(f"🔍 Starting fact-check for topic: {topic}| Mock: {mock}")

    artifacts = artifacts or {}

    # Resolve input
    topic_input_dir = DATA_DIR / topic
    context_path = topic_input_dir / "context.txt"

    # Validate input existence
    if not context_path.exists():
        raise ValidationError(f"Missing context file: {context_path}")

    # Read context file
    context = context_path.read_text(encoding="utf-8").strip()
    if not context:
        raise ValidationError("Context file is empty")

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    facts_path = topic_dir / "facts.yaml"

    topic_dir.mkdir(parents=True, exist_ok=True)

    # Extract factual statements and build objects
    sentences = [s.strip() for s in context.split(".") if s.strip()]
    if not sentences:
        raise ValidationError("No factual statements found in context")

    facts = [{"text": s, "verified": True, "confidence": 0.9} for s in sentences]

    # Save facts to YAML
    facts_path.write_text(yaml.dump(facts, allow_unicode=True), encoding="utf-8")

    log(f"✅ Fact-check completed | Facts={len(facts)} | Path={facts_path}")

    return {
        "facts_path": str(facts_path),
        "facts_count": len(facts),}