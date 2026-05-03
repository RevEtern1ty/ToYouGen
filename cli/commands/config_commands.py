from core.infrastructure.logging.logger import log
from core.service.config_service import get_effective_config, flatten_config


def cmd_config(topic: str) -> None:
    """
    Show effective generation config for a topic.
    """

    try:
        config = get_effective_config(topic)
    except ValueError as e:
        log(str(e))
        return

    log(f"⚙ Effective config for topic: {topic}")
    log("")

    for key, value in flatten_config(config):
        log(f"{key:<35} = {value}")
