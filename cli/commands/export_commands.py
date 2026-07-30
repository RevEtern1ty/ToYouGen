import json

from core.infrastructure.logging.logger import log
from core.service.export_package_service import (
    build_export_package,
    format_export_package_report,
    format_export_readiness_report,
    inspect_export_readiness,
)


def handle_export(args) -> int:
    if args.export_cmd == "package":
        report = build_export_package(
            args.topic,
            profile=args.profile,
            destination=args.dir,
            overwrite=args.yes,
        )
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            for line in format_export_package_report(report):
                log(line)
        return 0 if report["ok"] or args.allow_missing else 2

    if args.export_cmd == "readiness":
        report = inspect_export_readiness(
            args.topic,
            profile=args.profile,
        )
        if args.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        else:
            for line in format_export_readiness_report(report):
                log(line)
        return 0 if report["ok"] or args.allow_missing else 2

    log(f"Unknown export command: {args.export_cmd}")
    return 2
