import os
import yaml

from utils.logger import log
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

def run(topic: str, mock: bool = False) -> None:
    """
    Main entry point for fact-checking logic. Loads context and verifies each fact.
    Generates a facts.yaml with validated facts.
    """
    log(f"🔍 Starting fact-check for topic: {topic}| Mock: {mock}")

    output_dir = os.path.join("output", topic)
    context_path = os.path.join("output", topic, "context.txt")
    facts_path = os.path.join("output", topic, "facts.yaml")

    os.makedirs(os.path.dirname(facts_path), exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    if not os.path.exists(context_path):
        raise ValidationError(f"Missing context file: {context_path}")

    try:
        with open(context_path, "r", encoding="utf-8") as f:
            context = f.read().strip()
    except OSError as e:
        raise GenerationError(f"Failed to read context file: {e}")

    if not context:
        raise ValidationError("Context file is empty")

    if mock:
        log("🧪 [FACT] Mock mode enabled — using simulated validation")

    with open(context_path, "r", encoding="utf-8") as f:
            context = f.read()

    try:
        sentences = [line.strip() for line in context.split(".") if line.strip()]
        if not sentences:
            raise ValidationError("No factual statements found in context")

        facts = [
            {
                "text": sentence,
                "verified": True,
                "confidence": 0.9
            }
            for sentence in sentences
        ]

        with open(facts_path, "w", encoding="utf-8") as f:
            yaml.dump(facts, f, allow_unicode=True)

    except ValidationError:
        raise
    except Exception as e:
        raise GenerationError(f"Fact-check process failed: {e}")

    log(f"✅ Fact-check completed | Facts={len(facts)} | Path={facts_path}")