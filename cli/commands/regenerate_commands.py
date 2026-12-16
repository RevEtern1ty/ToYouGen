"""Regenerate selected text stages or assemble the current scene scripts."""

from __future__ import annotations

import json

from core.application.artifacts.dependency_service import ArtifactDependencyService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.application.production import ProductionCommand, ProductionCommandService


def handle_regenerate(args) -> int:
    if args.regenerate_kind == "final-script":
        return handle_assemble(args)
    if args.regenerate_kind == "downstream":
        return _preview_downstream(args)
    service = ProductionCommandService()
    payload = {
        "prompt_revision_id": args.prompt_revision,
        "mock": args.mock,
        "max_attempts": args.max_attempts,
        "execute": True,
    }
    if args.regenerate_kind == "outline":
        command_name = "generation.regenerate_outline"
    elif args.regenerate_kind == "scene-plan":
        command_name = "generation.generate_scene_plan"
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


def _preview_downstream(args) -> int:
    kind = {
        "outline_path": ArtifactKind.OUTLINE,
        "scenes_path": ArtifactKind.SCENE_PLAN,
        "scene_scripts_path": ArtifactKind.SCENE_SCRIPT,
        "script_path": ArtifactKind.FINAL_SCRIPT,
    }[args.artifact_key]
    service = ArtifactDependencyService()
    ref = ArtifactRef(kind, args.item_id)
    children = service.downstream_refs(args.topic, ref)
    rows = [
        {"artifact": item.to_dict(), "state": service.current_stale_state(args.topic, item).to_dict()}
        for item in children
    ]
    print(json.dumps({
        "topic": args.topic,
        "affected_downstream": rows,
        "outputs": [item.value for item in service.downstream_logical_targets(ref)],
    }, indent=2))
    return 4 if not args.plan and any(row["state"]["stale"] for row in rows) else 0
