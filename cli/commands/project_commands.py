"""Manage projects through the same registry, archive and deletion rules as the UI."""

import json
from pathlib import Path

from core.application.artifacts.text_factory_import import import_text_factory

from core.application.operator.recovery_service import RecoveryService
from core.application.projects import ProjectService
from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.topic_registry import get_topic
from exceptions.validation import ValidationError


def handle_project(args) -> int:
    result = _project_action(args, ProjectService())
    print(json.dumps(result, indent=2))
    return 0


def _project_action(args, service: ProjectService) -> dict:
    command = args.project_cmd
    if command == "list":
        return {"projects": service.list_projects()}
    topic = validate_topic_id(args.topic)
    if command == "import-legacy":
        return import_text_factory(Path(args.source), Path(args.destination), topic)
    if command == "create":
        return service.create_project(
            topic_id=topic, title=args.title or topic, niche=args.niche,
            cluster=args.cluster, episode=args.episode,
        )
    entry = get_topic(topic)
    if command == "inspect":
        return service.topic_document(topic)
    if command == "rename":
        if not (args.title or args.new_title):
            raise ValidationError("A new project title is required")
        return service.rename_project(topic, title=args.title or args.new_title)
    if command == "archive":
        return RecoveryService().archive(topic)
    if command == "restore":
        if entry.status != "archived":
            raise ValidationError("Only archived projects can be restored")
        return RecoveryService().unarchive(topic)
    if command == "delete":
        if args.dry_run:
            return {"topic_id": topic, "would_delete": True}
        if args.yes:
            return service.delete_project(topic, confirmation=topic)
    raise ValidationError("Unsupported project action")
