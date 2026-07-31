from __future__ import annotations

import argparse
import json

from core.application.operator import DiagnosticsService, OperatorSettingsService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect local ToYouGen operator configuration."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("doctor", help="Run first-run diagnostics.")
    subparsers.add_parser("port", help="Print the configured application port.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = OperatorSettingsService()
    if args.command == "port":
        print(settings.get_settings()["settings"]["application_port"])
        return 0
    result = DiagnosticsService(settings).run()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
