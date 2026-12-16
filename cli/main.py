"""Start the CLI and keep dependency diagnostics available before the application loads."""

import sys

from cli.parser import build_parser
from core.infrastructure.logging.logger import log
from exceptions.base import ToYouGenError


def handle_command(args) -> int:
    from cli.dispatcher import handle_command as dispatch

    return dispatch(args)


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return 2

    try:
        if args.command == "doctor":
            from cli.commands.doctor_commands import handle_doctor

            return handle_doctor(args)
        return handle_command(args)
    except (ToYouGenError, OSError, ValueError) as error:
        log(f"Command failed: {error}")
        return getattr(error, "exit_code", 2)


if __name__ == "__main__":
    sys.exit(main())
