from exceptions.base import ToYouGenError
from core.infrastructure.logging.logger import log
from cli.parser import build_parser

import sys
import traceback

handle_command = None


def _get_handle_command():
    global handle_command
    if handle_command is None:
        from cli.dispatcher import handle_command as loaded_handle_command

        handle_command = loaded_handle_command
    return handle_command


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "doctor":
            from cli.commands.doctor_commands import handle_doctor

            return handle_doctor(args)

        return _get_handle_command()(args)

    except ToYouGenError as e:
        log(f"Pipeline failed: {e}")
        return getattr(e, "exit_code", 2)

    except Exception as e:
        log(f"Unexpected error: {e}")
        traceback.print_exc()
        raise

if __name__ == "__main__":
    sys.exit(main())
