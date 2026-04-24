from core.infrastructure.config.yaml_loader import load_yaml_file
from core.infrastructure.storage.paths import BASE_DIR

APP_CONFIG_PATH = BASE_DIR / "core" / "config" / "app.yaml"
LOCAL_APP_CONFIG_PATH = BASE_DIR / "core" / "config" / "app.local.yaml"

def deep_merge(base: dict, override: dict) -> dict:
    """
    Recursively merge two dictionaries.

    Values from override win over values from base.
    """
    result = dict(base)

    for key, value in override.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value

    return result


def load_app_config() -> dict:
    """
    Load global app config.

    Priority:
        app.local.yaml > app.yaml
    """

    app_data = load_yaml_file(APP_CONFIG_PATH, missing_ok=True)
    local_data = load_yaml_file(LOCAL_APP_CONFIG_PATH, missing_ok=True)

    return deep_merge(app_data, local_data)