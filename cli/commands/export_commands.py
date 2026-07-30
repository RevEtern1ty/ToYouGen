from __future__ import annotations

import json

from core.application.artifacts.export_service import ExportService
from core.infrastructure.storage.paths import OUTPUT_DIR


def handle_export(args) -> int:
    if args.export_cmd == "final-script":
        result = ExportService(OUTPUT_DIR).export_final_script(
            args.topic,
            export_format=args.format,
            target=args.target,
            revision_id=args.revision,
        )
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0

    return 2
