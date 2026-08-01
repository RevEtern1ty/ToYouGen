from __future__ import annotations

import json

from core.application.production import ProductionCommand, ProductionCommandService


def handle_validate_artifact(args) -> int:
    return _execute_quality(
        args,
        "quality.validate_artifact",
    )


def handle_fact_check_artifact(args) -> int:
    return _execute_quality(
        args,
        "quality.fact_check_artifact",
    )


def _execute_quality(args, command_name: str) -> int:
    result = ProductionCommandService().execute(
        ProductionCommand(
            name=command_name,
            topic_id=args.topic,
            payload={
                "artifact_kind": args.artifact_kind,
                "artifact_id": args.artifact_id,
                "revision_id": args.revision,
                "execute": True,
            },
        )
    )
    completed = dict(result.payload)
    print(json.dumps(completed, indent=2))
    return 0 if completed["status"] == "SUCCEEDED" else 2
