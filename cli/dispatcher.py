from cli.commands.clean_commands import handle_clean
from cli.commands.config_commands import cmd_config
from cli.commands.delete_commands import handle_delete
from cli.commands.doctor_commands import handle_doctor
from cli.commands.export_commands import handle_export
from cli.commands.health_commands import handle_health
from cli.commands.inspect_commands import handle_inspect
from cli.commands.artifact_commands import handle_artifact
from cli.commands.list_commands import cmd_list
from cli.commands.lock_commands import handle_lock, handle_locks, handle_unlock
from cli.commands.prompt_commands import handle_prompt
from cli.commands.queue_commands import handle_queue
from cli.commands.regenerate_commands import handle_regenerate
from cli.commands.run_commands import handle_run
from cli.commands.status_commands import cmd_status
from cli.commands.topic_commands import handle_init, handle_set_status
from cli.commands.update_commands import handle_update, handle_update_file
from core.infrastructure.logging.logger import log


def handle_command(args) -> int:

    if args.command == "list":
        cmd_list()
        return 0

    if args.command == "status":
        cmd_status(args.topic)
        return 0

    if args.command == "config":
        cmd_config(args.topic)
        return 0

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

    if args.command == "doctor":
        return handle_doctor(args)

    if args.command == "prompt":
        return handle_prompt(args)

    if args.command == "artifact":
        return handle_artifact(args)

    if args.command == "regenerate":
        return handle_regenerate(args)

    if args.command == "export":
        return handle_export(args)

    if args.command == "run":
        return handle_run(args)

    log(f"Unknown command: {args.command}")
    return 2
