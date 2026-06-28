from __future__ import annotations

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.generate_outline import (
    _context_config,
    _read_facts_text,
    _validate_topic,
)
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    load_selected_outline,
    load_selected_scene_plan,
    load_selected_scene_scripts,
    write_json,
)
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    log(f"[TEXT] Generating scene scripts | Topic={topic} | Mock={mock}")

    _validate_topic(topic)
    artifacts = artifacts or {}
    context = context or {}

    outline_path = artifacts.get("outline_path")
    scenes_path = artifacts.get("scenes_path")
    if not outline_path:
        raise ValidationError("outline_path artifact missing")
    if not scenes_path:
        raise ValidationError("scenes_path artifact missing")

    outline_json = load_selected_outline(topic)
    scenes_json = load_selected_scene_plan(topic)

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
    )
    service.generate_scene_scripts(
        topic=topic,
        outline_json=outline_json,
        scenes_json=scenes_json,
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    scene_scripts_path = write_json(
        topic_dir / "scene_scripts.json",
        load_selected_scene_scripts(topic),
    )
    log(f"[TEXT] Scene scripts generated | Path={scene_scripts_path}")

    return {"scene_scripts_path": str(scene_scripts_path)}
