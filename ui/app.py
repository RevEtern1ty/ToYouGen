from __future__ import annotations

import argparse

from ui.backend.server import run_server


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local ToYouGen Text Factory UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument(
        "--allow-external",
        action="store_true",
        help="Allow a non-loopback bind on a trusted network.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_server(args.host, args.port, allow_external=args.allow_external)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
