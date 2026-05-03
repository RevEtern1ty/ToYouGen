from exceptions.base import ToYouGenError
from core.infrastructure.logging.logger import log
from cli.parser import build_parser
from cli.commands.clean_commands import handle_clean
from cli.commands.config_commands import cmd_config
from cli.commands.delete_commands import handle_delete
from cli.commands.health_commands import handle_health
from cli.commands.inspect_commands import handle_inspect
from cli.commands.list_commands import cmd_list
from cli.commands.lock_commands import handle_lock, handle_locks, handle_unlock
from cli.commands.queue_commands import handle_queue
from cli.commands.run_commands import handle_run
from cli.commands.status_commands import cmd_status
from cli.commands.topic_commands import handle_init
from cli.commands.update_commands import handle_update, handle_update_file

import sys
import traceback

def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return handle_command(args)

    except ToYouGenError as e:
        log(f"Pipeline failed: {e}")
        return getattr(e, "exit_code", 2)

    except Exception as e:
        log(f"Unexpected error: {e}")
        traceback.print_exc()
        raise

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

    if args.command == "queue":
        return handle_queue(args)

    if args.command == "health":
        return handle_health(args)

    if args.command == "delete":
        return handle_delete(args.delete_args)

    if args.command == "run":
        return handle_run(args)

    log(f"Unknown command: {args.command}")
    return 2

if __name__ == "__main__":
    sys.exit(main())
