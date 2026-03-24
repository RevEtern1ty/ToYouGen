import yaml
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
APP_CONFIG_PATH = BASE_DIR / "core/config/app.yaml"


def load_app_config() -> dict:
    if not APP_CONFIG_PATH.exists():
        raise FileNotFoundError(f"Missing app config: {APP_CONFIG_PATH}")

    return yaml.safe_load(APP_CONFIG_PATH.read_text()) or {}