"""Initialize topics, change their status and transfer verified backups."""

import json
from pathlib import Path

from core.application.operator.backup_service import BackupService
from core.application.topic.topic_initializer import init_topic
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import update_status


def handle_init(args) -> int:
    init_topic(
        args.topic,
        title=args.title,
        status=args.status,
        niche=args.niche,
        cluster=args.cluster,
        episode=args.episode,
        overwrite=args.overwrite,
    )
    return 0


def handle_set_status(args) -> int:
    update_status(args.topic, args.status)
    log(f"Topic status updated | topic={args.topic} | status={args.status}")
    return 0


def handle_package(args) -> int:
    backups = BackupService()
    if args.topic_cmd in {"import", "restore"}:
        result = backups.restore_package(Path(args.file), target_topic_id=args.topic)
    else:
        result = backups.export_package(
            args.topic,
            file=Path(args.file) if args.topic_cmd == "export" else None,
            directory=Path(args.dir) if args.topic_cmd == "backup" and args.dir else None,
            include_output=args.include_output,
        )
    print(json.dumps(result, indent=2))
    return 0
