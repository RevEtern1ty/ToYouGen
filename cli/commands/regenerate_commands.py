from __future__ import annotations

import json

from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)


def handle_regenerate(args) -> int:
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

    return 2
