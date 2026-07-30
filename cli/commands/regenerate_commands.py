from __future__ import annotations

import json

from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)
from core.production.content import generate_outline


def handle_regenerate(args) -> int:
    if args.regenerate_cmd == "outline":
        result = generate_outline.run(args.topic, mock=args.mock)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.regenerate_cmd == "scene":
        revision = SelectiveRegenerationService().regenerate_scene(
            args.topic,
            args.scene_id,
            mock=args.mock,
        )
        print(json.dumps(revision.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.regenerate_cmd == "scene-script":
        revision = SelectiveRegenerationService().regenerate_scene_script(
            args.topic,
            args.scene_id,
            mock=args.mock,
        )
        print(json.dumps(revision.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.regenerate_cmd == "downstream":
        artifact_key = {
            "outline_path": ArtifactKind.OUTLINE,
            "scenes_path": ArtifactKind.SCENES,
            "scene_scripts_path": ArtifactKind.SCENE_SCRIPT,
            "script_path": ArtifactKind.FINAL_SCRIPT,
        }.get(args.artifact_key)
        if artifact_key is None:
            print(json.dumps({
                "topic": args.topic,
                "artifact_key": args.artifact_key,
                "affected_downstream": [],
                "note": "This artifact is outside the canonical text revision chain.",
            }, indent=2))
            return 0
        plan = SelectiveRegenerationService().build_downstream_plan(
            args.topic,
            ArtifactRef(artifact_key),
        )
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        if args.plan:
            return 0
        blocked = any(
            item["state"] == "blocked"
            for item in plan.get("affected_downstream", [])
        )
        return 4 if blocked else 0

    if args.regenerate_cmd == "final-script":
        result = SelectiveRegenerationService().reassemble_final_script(args.topic)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    return 2
