import json

from core.infrastructure.logging.logger import log
from core.service.editable_artifact_service import (
    approve_editable_artifact,
    build_editable_artifact_diff,
    build_editable_artifact_status,
    format_editable_artifact_action,
    format_editable_artifact_diff,
    format_editable_revision_history,
    format_editable_artifact_status,
    import_editable_artifact,
    list_editable_artifact_revisions,
    publish_editable_artifact,
    restore_editable_artifact_revision,
)
from core.service.artifact_service import (
    attach_thumbnail_artifact,
    build_artifact_inventory,
    build_artifact_tree,
    build_stale_artifact_report,
    format_artifact_inventory,
    format_artifact_tree,
    format_stale_report,
    format_thumbnail_action,
)


def handle_artifact(args) -> int:
    if args.artifact_cmd == "tree":
        report = build_artifact_tree(product=args.product)
        return _emit(report, format_artifact_tree, json_output=args.json)

    if args.artifact_cmd == "current":
        report = build_artifact_inventory(args.topic, product=args.product)
        return _emit(report, format_artifact_inventory, json_output=args.json)

    if args.artifact_cmd == "stale":
        report = build_stale_artifact_report(args.topic, product=args.product)
        _emit(report, format_stale_report, json_output=args.json)
        has_stale_or_incomplete = bool(report["stale"] or report["incomplete"])
        return 2 if has_stale_or_incomplete else 0

    if args.artifact_cmd == "thumbnail":
        report = attach_thumbnail_artifact(args.topic, args.file)
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            for line in format_thumbnail_action("Thumbnail artifact attached", report):
                log(line)
        return 0

    if args.artifact_cmd == "editable":
        report = build_editable_artifact_status(args.topic, args.key)
        return _emit(report, format_editable_artifact_status, json_output=args.json)

    if args.artifact_cmd == "import":
        report = import_editable_artifact(
            args.topic,
            args.key,
            args.state,
            args.file,
        )
        return _emit_action(
            "Editable artifact imported",
            report,
            json_output=args.json,
        )

    if args.artifact_cmd == "approve":
        report = approve_editable_artifact(args.topic, args.key)
        return _emit_action(
            "Editable artifact approved",
            report,
            json_output=args.json,
        )

    if args.artifact_cmd == "diff":
        report = build_editable_artifact_diff(
            args.topic,
            args.key,
            args.from_source,
            args.to_source,
        )
        return _emit(report, format_editable_artifact_diff, json_output=args.json)

    if args.artifact_cmd == "publish":
        report = publish_editable_artifact(
            args.topic,
            args.key,
            args.source,
            product=args.product,
        )
        return _emit_action(
            "Editable artifact published",
            report,
            json_output=args.json,
        )

    if args.artifact_cmd == "history":
        report = list_editable_artifact_revisions(args.topic, args.key)
        return _emit(report, format_editable_revision_history, json_output=args.json)

    if args.artifact_cmd == "restore":
        report = restore_editable_artifact_revision(
            args.topic,
            args.key,
            args.revision_id,
            args.state,
        )
        return _emit_action(
            "Editable artifact revision restored",
            report,
            json_output=args.json,
        )

    log(f"Unknown artifact command: {args.artifact_cmd}")
    return 2


def _emit(report, formatter, *, json_output: bool) -> int:
    if json_output:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for line in formatter(report):
            log(line)
    return 0


def _emit_action(message: str, report, *, json_output: bool) -> int:
    if json_output:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for line in format_editable_artifact_action(message, report):
            log(line)
    return 0
