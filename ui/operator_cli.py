from __future__ import annotations

import argparse
import json

from core.application.operator import (
    DiagnosticsService,
    OperatorSettingsService,
    ReleaseService,
)
from core.version import APP_VERSION, release_metadata


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect local ToYouGen operator configuration."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("doctor", help="Run first-run diagnostics.")
    subparsers.add_parser("port", help="Print the configured application port.")
    subparsers.add_parser("version", help="Print the application version.")
    subparsers.add_parser(
        "release-info", help="Print version and schema compatibility metadata."
    )
    subparsers.add_parser(
        "migrate", help="Apply supported application data migrations."
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = OperatorSettingsService()
    if args.command == "version":
        print(APP_VERSION)
        return 0
    if args.command == "port":
        print(settings.get_settings()["settings"]["application_port"])
        return 0
    release = ReleaseService(settings)
    if args.command == "release-info":
        print(json.dumps({**release_metadata(), **release.inspect()}, indent=2))
        return 0
    if args.command == "migrate":
        print(json.dumps(release.migrate(), indent=2, ensure_ascii=False))
        return 0
    result = DiagnosticsService(settings).run()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
