from core.infrastructure.logging.logger import log
from core.service.config_service import get_effective_config, flatten_config


def cmd_config(topic: str) -> None:
    """
    Show effective generation config for a topic.
    """

    config = get_effective_config(topic)

    log(f"[CONFIG] Effective config for topic: {topic}")
    log("")

    for key, value in flatten_config(config):
        log(f"{key:<35} = {value}")
