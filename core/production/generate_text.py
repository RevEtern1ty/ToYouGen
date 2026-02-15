import os
import yaml
from utils.logger import log
from utils.openai_client import generate_script

def run(topic: str, mock: bool = False)-> None:
    """
    Main entry point for script generation logic.
    Generates a script using validated facts from facts.yaml
    and saves the output to output/{topic}/script.txt
    """
    log(f"🖋️ Starting script generation for: {topic} | Mock: {mock}")

    try:
        facts_path = os.path.join("output", topic, "facts.yaml")
        output_dir = os.path.join("output", topic)
        os.makedirs(output_dir, exist_ok=True)

        if not os.path.exists(facts_path):
            raise FileNotFoundError(f"Missing facts file: {facts_path}")


        with open(facts_path, "r", encoding="utf-8") as f:
            facts = yaml.safe_load(f)

        fact_texts = [fact["text"] for fact in facts if fact.get("verified")]
        if not fact_texts:
            raise ValueError("No verified facts found to generate script.")

        if mock:
            script = "\n".join([f"Scene {i+1}: {fact}" for i, fact in enumerate(fact_texts)])
        else:
            script = generate_script(fact_texts)

        script_path = os.path.join(output_dir, "script.txt")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script)

        log(f"✅ Script saved to: {script_path}")

    except Exception as e:
        log(f"❌ Error during script generation: {e}")
        raise
