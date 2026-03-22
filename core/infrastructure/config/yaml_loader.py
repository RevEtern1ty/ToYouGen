import yaml
from pathlib import Path


def load_yaml_file(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    return yaml.safe_load(path.read_text()) or {}