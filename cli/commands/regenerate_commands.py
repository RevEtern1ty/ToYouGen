from __future__ import annotations

import json

from core.application.production import ProductionCommand, ProductionCommandService


def handle_regenerate(args) -> int:
    service = ProductionCommandService()
    payload = {
        "prompt_revision_id": args.prompt_revision,
        "mock": args.mock,
        "max_attempts": args.max_attempts,
        "execute": True,
    }
    if args.regenerate_kind == "outline":
        command_name = "generation.regenerate_outline"
    elif args.regenerate_kind == "scene":
        command_name = "generation.regenerate_scene"
        payload["scene_id"] = args.scene
    else:
        command_name = "generation.regenerate_scene_script"
        payload["scene_id"] = args.scene
    result = service.execute(
        ProductionCommand(
            name=command_name,
            topic_id=args.topic,
            payload=payload,
        )
    )
    completed = dict(result.payload)
    print(json.dumps(completed, indent=2))
    return 0 if completed["status"] == "SUCCEEDED" else 2


def handle_assemble(args) -> int:
    result = ProductionCommandService().execute(
        ProductionCommand(
            name="generation.assemble_final_script",
            topic_id=args.topic,
            payload={
                "max_attempts": args.max_attempts,
                "execute": True,
            },
        )
    )
    completed = dict(result.payload)
    print(json.dumps(completed, indent=2))
    return 0 if completed["status"] == "SUCCEEDED" else 2
