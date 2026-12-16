"""Run runtime maintenance, backup and recovery operations from the terminal."""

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
    backup = subparsers.add_parser(
        "backup", help="Create a checksum-verified project backup."
    )
    backup.add_argument("--topic")
    backup.add_argument("--include-exports", action="store_true")
    restore = subparsers.add_parser(
        "restore", help="Restore a project from a verified backup."
    )
    restore.add_argument("backup_id")
    restore.add_argument("--source-topic")
    restore.add_argument("--target-topic")
    subparsers.add_parser("logs", help="Print a redacted recent log snapshot.")
    subparsers.add_parser(
        "support-bundle", help="Export a redacted local support bundle."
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
    if args.command == "backup":
        from core.application.operator import BackupService

        backups = BackupService(settings)
        result = (
            backups.create_project_backup(
                args.topic,
                include_exports=args.include_exports,
            )
            if args.topic
            else backups.create_all_backup(
                include_exports=args.include_exports
            )
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.command == "restore":
        from core.application.operator import BackupService

        result = BackupService(settings).restore_project(
            args.backup_id,
            source_topic_id=args.source_topic,
            target_topic_id=args.target_topic,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    if args.command in {"logs", "support-bundle"}:
        from core.application.operator import OperatorLogService

        logs = OperatorLogService(settings)
        result = (
            logs.recent()
            if args.command == "logs"
            else logs.export_support_bundle()
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    result = DiagnosticsService(settings).run()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
