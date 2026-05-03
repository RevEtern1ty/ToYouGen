from cli.utils.delete_arg_parser import (
    add_yes_dry_run_args,
    build_delete_action_parser,
    parse_delete_args,
)
from core.application.delete import (
    delete_artifact,
    delete_locks,
    delete_pipeline_result,
    delete_step_artifacts,
    delete_topic_data,
    delete_topic_full,
    delete_topic_output,
)
from core.application.topic.delete_topic import delete_topic
from core.infrastructure.logging.logger import log


def handle_delete(delete_args: list[str]) -> int:
    if not delete_args:
        log("Delete target is required.")
        log("Legacy: python -m cli.main delete <topic>")
        log("Explicit: python -m cli.main delete topic <topic> --yes")
        return 2

    target = delete_args[0]

    # Preserve legacy delete behavior for existing scripts.
    if target not in {"topic", "data", "output", "artifact", "step", "locks", "result"}:
        if len(delete_args) != 1:
            log("Legacy delete accepts only one topic argument.")
            return 2

        delete_topic(target)
        return 0

    if len(delete_args) == 1:
        delete_topic(target)
        return 0

    if target == "topic":
        parser = build_delete_action_parser("delete topic")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing full topic delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_full(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "data":
        parser = build_delete_action_parser("delete data")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing data delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_data(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "output":
        parser = build_delete_action_parser("delete output")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing output delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_output(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "artifact":
        parser = build_delete_action_parser("delete artifact")
        parser.add_argument("topic")
        parser.add_argument("--path", required=True)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_artifact(
                parsed.topic,
                parsed.path,
                force=parsed.force,
                dry_run=parsed.dry_run,
            )
        )

    if target == "step":
        parser = build_delete_action_parser("delete step")
        parser.add_argument("topic")
        parser.add_argument("--step", required=True)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_step_artifacts(
                parsed.topic,
                parsed.step,
                force=parsed.force,
                dry_run=parsed.dry_run,
            )
        )

    if target == "locks":
        parser = build_delete_action_parser("delete locks")
        parser.add_argument("topic")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_locks(
                parsed.topic,
                dry_run=parsed.dry_run,
            )
        )

    if target == "result":
        parser = build_delete_action_parser("delete result")
        parser.add_argument("topic")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_pipeline_result(
                parsed.topic,
                dry_run=parsed.dry_run,
            )
        )

    log(f"Unknown delete target: {target}")
    return 2


def finish_delete_result(result: dict) -> int:
    log(
        f"Delete {result['action']} | topic={result['topic']} | "
        f"dry_run={result['dry_run']}"
    )

    if result["deleted"]:
        label = "Would delete" if result["dry_run"] else "Deleted"
        for item in result["deleted"]:
            log(f"{label}: {item['path']}")

    for item in result["skipped"]:
        log(f"Skipped: {item['path']} ({item['reason']})")

    for warning in result["warnings"]:
        log(f"Warning: {warning}")

    for error in result["errors"]:
        log(f"Error: {error}")

    if result["success"]:
        log("Delete completed.")
        return 0

    log("Delete failed.")
    return 2
