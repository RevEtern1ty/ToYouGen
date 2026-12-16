"""Export selected text independently while enforcing production checks on video."""

import json
from pathlib import Path

from core.application.artifacts.export_service import ExportService
from core.application.export import FirstVideoExportService
from core.application.workspace import TopicWorkspaceService
from core.domain.export_readiness import ExportReadinessError
from core.application.topic.validation import validate_topic_id


def handle_export(args) -> int:
    topic = validate_topic_id(args.topic)
    if args.export_cmd == "final-script":
        result = ExportService().export_final_script(
            topic, export_format=args.format, target=args.target, revision_id=args.revision,
        )
        print(json.dumps(result.to_dict(), indent=2))
        return 0

    service = FirstVideoExportService(
        workspace_service=TopicWorkspaceService(),
        exports_dir=Path(args.dir).resolve() if args.dir else None,
    )
    readiness = service.readiness(topic)
    if readiness["status"] == "NOT_READY":
        print(json.dumps({"exported": False, "readiness": readiness}, indent=2))
        return 0 if args.allow_incomplete else 4
    try:
        result = service.create_export(topic)
    except ExportReadinessError:
        print(json.dumps({"exported": False, "readiness": service.readiness(topic)}, indent=2))
        return 4
    print(json.dumps({"exported": True, "export": result}, indent=2))
    return 0
