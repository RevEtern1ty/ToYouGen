import os
import yaml

from utils.logger import log
from utils.openai_client import generate_script
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

def run(topic: str, mock: bool = False)-> None:
    """
    Main entry point for script generation logic.
    Generates a script using validated facts from facts.yaml
    and saves the output to output/{topic}/script.txt
    """
    log(f"🖋️ [TEXT] Generating script | Topic={topic} | Mock={mock}")

    output_dir = os.path.join("output", topic)
    facts_path = os.path.join(output_dir, "facts.yaml")
    script_path = os.path.join(output_dir, "script.txt")

    # Validation
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    if not os.path.exists(facts_path):
        raise ValidationError (f"Missing facts file: {facts_path}")


   # Loading & Validation facts
    try:
        with open(facts_path, "r", encoding="utf-8") as f:
            facts = yaml.safe_load(f)
    except Exception as e:
        raise ValidationError(f"Failed to read facts.yaml: {e}")

    if not isinstance(facts, list):
        raise ValidationError("facts.yaml must contain a list of facts")

    verified_facts = [
        fact.get("text")
        for fact in facts
        if isinstance(fact, dict) and fact.get("verified") and fact.get("text")
    ]

    if not verified_facts:
        raise ValidationError("No verified facts found to generate script")

    #Generate script
    try:
        if mock:
            log(f"🧪 [TEXT] Mock mode enabled | Facts={len(verified_facts)}")
            script = "\n".join(
                f"Scene {i + 1}: {fact}"
                for i, fact in enumerate(verified_facts)
            )
        else:
            script = generate_script(verified_facts)
    except Exception as e:
        raise GenerationError(f"Script generation failed: {e}")

    if not script or not script.strip():
        raise GenerationError("Generated script is empty")

    #Save result
    try:
        os.makedirs(output_dir, exist_ok=True)
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script)
    except OSError as e:
        raise GenerationError(f"Failed to write script file: {e}")

    log(f"✅ [TEXT] Script generated | Path={script_path} | Lines={len(script.splitlines())}")
