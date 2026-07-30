from __future__ import annotations

import json

from core.application.topic.project_lifecycle_service import ProjectLifecycleService


def handle_project(args) -> int:
    service = ProjectLifecycleService()
    if args.project_cmd == "create":
        project = service.create_project(
            args.topic,
            title=args.title,
            niche=args.niche,
            cluster=args.cluster,
            episode=args.episode,
        )
        return _emit(project.to_dict(), args.json)
    if args.project_cmd == "list":
        return _emit(
            {"projects": [item.to_dict() for item in service.list_projects()]},
            args.json,
        )
    if args.project_cmd == "inspect":
        return _emit(service.open_project(args.topic).to_dict(), args.json)
    if args.project_cmd == "archive":
        return _emit(service.archive_project(args.topic).to_dict(), args.json)
    if args.project_cmd == "restore":
        return _emit(service.restore_project(args.topic).to_dict(), args.json)
    if args.project_cmd == "rename":
        return _emit(
            service.rename_project(
                args.topic,
                args.new_topic,
                title=args.title,
            ).to_dict(),
            args.json,
        )
    if args.project_cmd == "delete":
        result = service.delete_project(
            args.topic,
            yes=args.yes,
            dry_run=args.dry_run,
        )
        _emit(result, args.json)
        return 0 if result["success"] else 2
    return 2


def _emit(payload: object, json_output: bool) -> int:
    if json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False))
    return 0
