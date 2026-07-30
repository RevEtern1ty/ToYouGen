import json

from core.infrastructure.logging.logger import log
from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError


def cmd_config(topic: str) -> None:
    """
    Show effective generation config for a topic.
    """

    from core.service.config_service import get_effective_config

    _print_config(topic, get_effective_config(topic))


def handle_config(args) -> int:
    mode, topic = _resolve_config_mode(args)
    json_output = bool(getattr(args, "json", False))

    if mode == "get":
        from core.service.config_service import get_effective_config

        config = get_effective_config(topic)
        if json_output:
            print(json.dumps({"topic": topic, "config": config}, indent=2, sort_keys=True))
        else:
            _print_config(topic, config)
        return 0

    if mode == "validate":
        report = _validate_config(topic)
        if json_output:
            print(json.dumps(report, indent=2, sort_keys=True))
        elif report["ok"]:
            log(f"[CONFIG] Config valid for topic: {topic}")
        else:
            log(f"[CONFIG] Config invalid for topic: {topic}")
            for error in report["errors"]:
                log(f"[ERROR] {error}")
        return 0 if report["ok"] else 2

    if mode == "set":
        report = _set_config(topic, args.key, args.value)
        if json_output:
            print(json.dumps(report, indent=2, sort_keys=True))
        elif report["ok"]:
            log(f"[CONFIG] Updated {report['key']} for topic: {topic}")
            log(f"Path: {report['path']}")
            log(f"Value: {report['value']}")
        else:
            log(f"[CONFIG] Config update failed for topic: {topic}")
            for error in report["errors"]:
                log(f"[ERROR] {error}")
        return 0 if report["ok"] else 2


    from core.service.config_service import get_effective_config

    config = get_effective_config(topic)
    if json_output:
        print(json.dumps({"topic": topic, "config": config}, indent=2, sort_keys=True))
    else:
        _print_config(topic, config)
    return 0


def _print_config(topic: str, config: dict) -> None:
    from core.service.config_service import flatten_config

    log(f"[CONFIG] Effective config for topic: {topic}")
    log("")

    for key, value in flatten_config(config):
        log(f"{key:<35} = {value}")


def _validate_config(topic: str) -> dict:
    try:
        from core.service.config_service import build_config_report

        return build_config_report(topic)
    except ToYouGenError as exc:
        return {
            "topic": topic,
            "ok": False,
            "config": None,
            "errors": [str(exc)],
        }
    except ModuleNotFoundError as exc:
        return {
            "topic": topic,
            "ok": False,
            "config": None,
            "errors": [f"Missing dependency: {exc.name}"],
        }


def _set_config(topic: str, key: str, value: str) -> dict:
    try:
        from core.service.config_service import set_topic_config_value

        report = set_topic_config_value(topic, key, value)
        return {"ok": True, "errors": [], **report}
    except ToYouGenError as exc:
        return {
            "topic": topic,
            "key": key,
            "value": value,
            "ok": False,
            "path": None,
            "config": None,
            "errors": [str(exc)],
        }
    except ModuleNotFoundError as exc:
        return {
            "topic": topic,
            "key": key,
            "value": value,
            "ok": False,
            "path": None,
            "config": None,
            "errors": [f"Missing dependency: {exc.name}"],
        }


def _resolve_config_mode(args) -> tuple[str, str]:
    first = args.config_target
    second = args.topic
    key = args.key
    value = args.value

    if first in {"get", "validate"}:
        if not second:
            raise ValidationError(f"config {first} requires a topic")
        if key or value:
            raise ValidationError(f"config {first} accepts only a topic")
        return first, second

    if first == "set":
        if not second or not key or value is None:
            raise ValidationError("config set requires: config set <topic> <key> <value>")
        return "set", second

    if second or key or value:
        raise ValidationError(
            "Use either 'config <topic>' or 'config get|validate <topic>' "
            "or 'config set <topic> <key> <value>'"
        )

    return "show", first
