from pathlib import Path

import core.production.content.text_generation.artifact_store as artifact_store
from core.production.content.text_generation import StructuredTextGenerationService


def test_mock_service_generates_candidates_and_selected_artifacts(monkeypatch):
    output_dir = Path("output") / ".test_text_generation"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)

    service = StructuredTextGenerationService(mock=True)

    outline = service.generate_outline(
        topic="demo_topic",
        context_text="Demo topic happened in a documented context.",
        facts_text="- fact_001: Demo topic happened in a documented context.",
    )
    scenes = service.generate_scene_plan(
        topic="demo_topic",
        outline_json=outline,
        context_text="Demo topic happened in a documented context.",
        facts_text="- fact_001: Demo topic happened in a documented context.",
    )
    scene_scripts = service.generate_scene_scripts(
        topic="demo_topic",
        outline_json=outline,
        scenes_json=scenes,
        facts_text="- fact_001: Demo topic happened in a documented context.",
    )

    text_dir = output_dir / "demo_topic" / "text_generation"
    assert list((text_dir / "outline_candidates").glob("outline_*.json"))
    assert list((text_dir / "scene_plan_candidates").glob("scenes_*.json"))
    assert (text_dir / "outline_selected.json").exists()
    assert (text_dir / "scenes_selected.json").exists()
    assert (text_dir / "scene_scripts_selected.json").exists()
    assert list((text_dir / "scene_script_candidates").glob("scene_001_v*.json"))
    assert list((text_dir / "prompts").glob("outline_*.txt"))
    assert len(scene_scripts["scenes"]) == len(scenes["scenes"])
