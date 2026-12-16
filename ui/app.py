"""Start the local browser workspace and serve the frontend."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from ui.backend.server import run_server
from core.application.operator import ReleaseService
from exceptions.validation import ValidationError


LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the local ToYouGen browser workspace."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        choices=LOOPBACK_HOSTS,
        help="Loopback interface only; remote binding is intentionally disabled",
    )
    parser.add_argument("--port", default=8765, type=int)
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    return args


def main() -> int:
    args = parse_args()
    try:
        ReleaseService().ensure_compatible()
        run_server(args.host, args.port)
    except ValidationError as error:
        print(f"Could not open ToYouGen application data: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(
            f"Could not start ToYouGen on {args.host} (port {args.port}): {error}. "
            "Check the address and port, or try --host 127.0.0.1 --port 8877.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
