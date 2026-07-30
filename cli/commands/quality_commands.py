from __future__ import annotations

import json

from core.application.quality.quality_action_service import QualityActionService
from core.service.quality_report_service import QualityReportService


def handle_quality(args) -> int:
    if args.quality_cmd == "report":
        report = QualityReportService().load_quality_report(
            args.topic,
            target=args.target,
            revision_id=args.revision,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        bindings = (report["validation"]["binding"], report["fact_check"]["binding"])
        current = all(item["is_current_for_target"] for item in bindings)
        return 0 if current or not args.strict else 4

    service = QualityActionService()
    if args.quality_cmd == "validate":
        result = service.validate_final_script(
            args.topic,
            target=args.target,
            revision_id=args.revision,
        )
    elif args.quality_cmd == "fact-check":
        result = service.fact_check_final_script(
            args.topic,
            target=args.target,
            revision_id=args.revision,
        )
    else:
        return 2
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0
