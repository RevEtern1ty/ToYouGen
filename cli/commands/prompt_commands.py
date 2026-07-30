import json

from core.infrastructure.logging.logger import log
from core.service.prompt_template_service import (
    build_prompt_diff_report,
    build_prompt_validation_report,
    export_prompt_template,
    format_prompt_diff_report,
    format_prompt_revision_history,
    format_prompt_validation_report,
    import_prompt_template,
    list_prompt_template_revisions,
    restore_prompt_template_revision,
)


def handle_prompt(args) -> int:
    if args.prompt_cmd == "validate":
        report = build_prompt_validation_report(args.topic, purpose=args.purpose)
        _emit(report, format_prompt_validation_report, json_output=args.json)
        return 0 if report["ok"] else 2

    if args.prompt_cmd == "diff":
        report = build_prompt_diff_report(args.topic, args.purpose)
        _emit(report, format_prompt_diff_report, json_output=args.json)
        return 0

    if args.prompt_cmd in {"activate", "import"}:
        report = import_prompt_template(args.topic, args.purpose, args.file)
        _emit_action_report("Prompt template activated", report, json_output=args.json)
        return 0

    if args.prompt_cmd == "export":
        report = export_prompt_template(args.topic, args.purpose, args.file)
        _emit_action_report("Prompt template exported", report, json_output=args.json)
        return 0

    if args.prompt_cmd == "history":
        report = list_prompt_template_revisions(args.topic, args.purpose)
        _emit(report, format_prompt_revision_history, json_output=args.json)
        return 0

    if args.prompt_cmd == "restore":
        report = restore_prompt_template_revision(
            args.topic,
            args.purpose,
            args.revision_id,
        )
        _emit_action_report("Prompt template restored", report, json_output=args.json)
        return 0

    log(f"Unknown prompt command: {args.prompt_cmd}")
    return 2


def _emit(report, formatter, *, json_output: bool) -> None:
    if json_output:
        print(json.dumps(report, indent=2, sort_keys=True))
        return

    for line in formatter(report):
        log(line)


def _emit_action_report(message: str, report: dict, *, json_output: bool) -> None:
    if json_output:
        print(json.dumps(report, indent=2, sort_keys=True))
        return

    log(message)
    log(f"Topic: {report['topic']}")
    log(f"Purpose: {report['purpose']}")
    log(f"Path: {report['path']}")
    if report.get("revision"):
        log(f"Revision: {report['revision']['revision_id']}")
