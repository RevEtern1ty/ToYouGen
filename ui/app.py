from __future__ import annotations

import argparse
import os
from collections.abc import Sequence

from ui.backend.server import run_server
from core.application.operator import ReleaseService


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
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    ReleaseService().ensure_compatible()
    os.environ["TOYOUGEN_ACTIVE_PORT"] = str(args.port)
    run_server(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
