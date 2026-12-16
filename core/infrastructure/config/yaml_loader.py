"""Load YAML configuration and report malformed input."""

import yaml
from pathlib import Path


def load_yaml_file(path: Path, missing_ok: bool = False) -> dict:
    """
    Load YAML file and return a dict.=
    """

    if not path.exists():
        if missing_ok:
            return {}
        raise FileNotFoundError(f"Missing file: {path}")

    data = yaml.safe_load(path.read_text(encoding="utf-8"))

    if data is None:
        return {}

    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping/dict: {path}")

    return data