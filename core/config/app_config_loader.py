from core.infrastructure.config.yaml_loader import load_yaml_file
from core.infrastructure.storage.paths import BASE_DIR

APP_CONFIG_PATH = BASE_DIR / "core" / "config" / "app.yaml"


def load_app_config() -> dict:
    return load_yaml_file(APP_CONFIG_PATH, missing_ok=True)