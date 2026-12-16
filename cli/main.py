"""Start the CLI and keep dependency diagnostics available before the application loads."""

import sys

from cli.parser import build_parser
from core.infrastructure.logging.logger import diagnostic_stream, log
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

    machine_output = getattr(args, "json", False) or args.command in {
        "topic", "project", "artifact", "jobs", "job", "quality", "export", "production",
        "regenerate", "assemble", "validate-artifact", "fact-check-artifact", "prompt",
    }
    with diagnostic_stream(machine_output):
        return _run(args)


def _run(args) -> int:
    try:
        if args.command == "doctor":
            from cli.commands.doctor_commands import handle_doctor

            return handle_doctor(args)
        return handle_command(args)
    except ToYouGenError as error:
        log(f"Pipeline failed: {error}")
        return error.exit_code
    except (OSError, ValueError) as error:
        log(f"Command failed: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
