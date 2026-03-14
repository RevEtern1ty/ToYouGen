import os
import yaml

def load_yaml(path: str) -> dict:
    """
    Load a YAML file and return contents as a dictionary.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing config file: {path}")

    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def load_config(topic: str) -> dict:
    """
    Loads the config.yaml file for the given topic inside data/{topic}/otiot
    """
    return load_yaml(os.path.join("data", topic, "config.yaml"))

def load_facts(topic: str) -> dict:
    """
    Loads the facts.yaml file for the given topic inside data/{topic}/
    """
    return load_yaml(os.path.join("data", topic, "facts.yaml"))

def load_context(topic: str) -> str:
    """
    Loads the context.txt file for the given topic inside data/{topic}/
    Returns it as a plain text string.
    """
    path = os.path.join("data", topic, "context.txt")
    if not os.path.exists(path):
        return ""

    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()