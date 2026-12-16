"""Route parsed commands to the matching application handlers."""

from cli.commands.export_commands import handle_export
from cli.commands.artifact_commands import handle_artifact
from cli.commands.project_commands import handle_project
from cli.commands.clean_commands import handle_clean
from cli.commands.config_commands import handle_config
from cli.commands.delete_commands import handle_delete
from cli.commands.health_commands import handle_health
from cli.commands.inspect_commands import handle_inspect
from cli.commands.list_commands import cmd_list
from cli.commands.lock_commands import handle_lock, handle_locks, handle_unlock
from cli.commands.queue_commands import handle_queue
from cli.commands.prompt_commands import handle_prompt
from cli.commands.production_commands import handle_production
from cli.commands.regenerate_commands import (
    handle_assemble,
    handle_regenerate,
)
from cli.commands.quality_commands import (
    handle_quality,
    handle_fact_check_artifact,
    handle_validate_artifact,
)
from cli.commands.job_commands import handle_jobs
from cli.commands.run_commands import handle_run
from cli.commands.status_commands import cmd_status
from cli.commands.topic_commands import handle_init, handle_package, handle_set_status
from cli.commands.update_commands import handle_update, handle_update_file
from core.infrastructure.logging.logger import log


def handle_command(args) -> int:

    if args.command == "export":
        return handle_export(args)

    if args.command == "quality":
        return handle_quality(args)

    if args.command == "project":
        return handle_project(args)

    if args.command == "artifact":
        return handle_artifact(args)

    if args.command == "list":
        cmd_list()
        return 0

    if args.command == "status":
        cmd_status(args.topic)
        return 0

    if args.command == "config":
        return handle_config(args)

    if args.command == "lock":
        return handle_lock(args)

    if args.command == "unlock":
        return handle_unlock(args)

    if args.command == "locks":
        return handle_locks(args)

    if args.command == "update":
        return handle_update(args)

    if args.command == "update-file":
        return handle_update_file(args)

    if args.command == "inspect":
        return handle_inspect(args)

    if args.command == "clean":
        return handle_clean(args)

    if args.command == "topic":
        return handle_package(args)

    if args.command == "init":
        return handle_init(args)

    if args.command == "set-status":
        return handle_set_status(args)

    if args.command == "queue":
        return handle_queue(args)

    if args.command == "health":
        return handle_health(args)

    if args.command == "delete":
        return handle_delete(args.delete_args)

    if args.command == "prompt":
        return handle_prompt(args)

    if args.command == "regenerate":
        return handle_regenerate(args)

    if args.command == "assemble":
        return handle_assemble(args)

    if args.command == "validate-artifact":
        return handle_validate_artifact(args)

    if args.command == "fact-check-artifact":
        return handle_fact_check_artifact(args)

    if args.command in {"job", "jobs"}:
        return handle_jobs(args)

    if args.command == "production":
        return handle_production(args)

    if args.command == "run":
        return handle_run(args)

    log(f"Unknown command: {args.command}")
    return 2
