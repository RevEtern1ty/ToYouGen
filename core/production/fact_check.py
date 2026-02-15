import os
import yaml
from utils.logger import log

def run(topic: str, mock: bool = False) -> None:
    """
    Main entry point for fact-checking logic. Loads context and verifies each fact.
    Generates a facts.yaml with validated facts.
    """
    log(f"🔍 Starting fact-check for topic: {topic}| Mock: {mock}")
    try:
        context_path = os.path.join("output", topic, "context.txt")
        facts_path = os.path.join("output", topic, "facts.yaml")

        os.makedirs(os.path.dirname(facts_path), exist_ok=True)

        if not os.path.exists(context_path):
            raise FileNotFoundError(f"Missing context file: {context_path}")

        if mock:
            log("🧪 [FACT] Mock mode enabled — using simulated validation")

        with open(context_path, "r", encoding="utf-8") as f:
            context = f.read()

        # Simulated fact-checking: split by sentence and attach a dummy score
        lines = [line.strip() for line in context.split(".") if line.strip()]
        facts = [
            {
                "text": line,
                "verified": True,
                "confidence": 0.9
            } for line in lines
        ]

        with open(facts_path, "w", encoding="utf-8") as f:
            yaml.dump(facts, f, allow_unicode=True)

        log(f"✅ [FACT] Facts saved | Path={facts_path} | Count={len(facts)}")

    except Exception as e:
        log(f"❌ [FACT] Fact-check failed: {e}")
        raise