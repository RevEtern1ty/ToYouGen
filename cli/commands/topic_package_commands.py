import json

from core.infrastructure.logging.logger import log
from core.service.topic_package_service import (
    backup_topic_package,
    export_topic_package,
    format_topic_package_report,
    import_topic_package,
    restore_topic_package,
)
from exceptions.base import ToYouGenError


def handle_topic(args) -> int:
    if args.topic_cmd == "export":
        return _handle_action(
            lambda: export_topic_package(
                args.topic,
                args.file,
                include_output=args.include_output,
            ),
            "Topic package exported",
            json_output=args.json,
        )

    if args.topic_cmd == "backup":
        return _handle_action(
            lambda: backup_topic_package(
                args.topic,
                args.dir,
                include_output=args.include_output,
            ),
            "Topic backup created",
            json_output=args.json,
        )

    if args.topic_cmd == "import":
        return _handle_action(
            lambda: import_topic_package(
                args.file,
                topic=args.topic,
                overwrite=args.yes,
            ),
            "Topic package imported",
            json_output=args.json,
        )

    if args.topic_cmd == "restore":
        return _handle_action(
            lambda: restore_topic_package(
                args.file,
                topic=args.topic,
                overwrite=args.yes,
            ),
            "Topic backup restored",
            json_output=args.json,
        )

    log(f"Unknown topic command: {args.topic_cmd}")
    return 2


def _handle_action(action, message: str, *, json_output: bool) -> int:
    try:
        report = action()
    except ToYouGenError as exc:
        if not json_output:
            raise
        print(json.dumps(_error_report(exc), indent=2, sort_keys=True))
        return getattr(exc, "exit_code", 2)
    except ModuleNotFoundError as exc:
        if not json_output:
            raise
        print(
            json.dumps(
                {
                    "ok": False,
                    "errors": [f"Missing dependency: {exc.name}"],
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 2

    if json_output:
        print(json.dumps({"ok": True, **report}, indent=2, sort_keys=True))
    else:
        for line in format_topic_package_report(message, report):
            log(line)
    return 0


def _error_report(exc: ToYouGenError) -> dict:
    return {
        "ok": False,
        "errors": [str(exc)],
    }
