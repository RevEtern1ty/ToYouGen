from exceptions.base import ToYouGenError
from core.infrastructure.logging.logger import log
from cli.dispatcher import handle_command
from cli.parser import build_parser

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

if __name__ == "__main__":
    sys.exit(main())
