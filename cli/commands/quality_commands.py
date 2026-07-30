import json

from core.infrastructure.logging.logger import log
from core.service.quality_service import build_quality_report, format_quality_report


def handle_quality(args) -> int:
    if args.quality_cmd != "report":
        log(f"Unknown quality command: {args.quality_cmd}")
        return 2

    report = build_quality_report(args.topic)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for line in format_quality_report(report):
            log(line)

    return 0 if (report["strict_passed"] if args.strict else report["passed"]) else 2
