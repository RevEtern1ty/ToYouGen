"""Exercise generation, validation and retries for structured responses."""

import pytest

import core.production.content.text_generation.artifact_store as artifact_store
from core.production.content.text_generation import StructuredTextGenerationService
from core.production.content.text_generation.providers import LocalHttpTextProvider
from exceptions.generation import GenerationError


def test_mock_service_generates_candidates_and_selected_artifacts(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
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
    assert list((text_dir / "raw_responses" / "outline").glob("outline_*.txt"))
    assert list((text_dir / "raw_responses" / "scene_plan").glob("scene_plan_*.txt"))
    assert list(
        (text_dir / "raw_responses" / "scene_scripts").glob("scene_001_*.txt")
    )
    assert len(scene_scripts["scenes"]) == len(scenes["scenes"])


def test_mock_narration_uses_each_scene_point_once(tmp_path, monkeypatch):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path)
    service = StructuredTextGenerationService(mock=True)
    facts = ["The axle stays in the fork.", "Spokes connect the hub to the rim."]
    inputs = {
        "topic": "wheel",
        "facts_text": "\n".join(facts),
        "context_text": "How the wheel turns.",
    }

    outline = service.generate_outline(**inputs)
    scenes = service.generate_scene_plan(outline_json=outline, **inputs)
    scripts = service.generate_scene_scripts(
        topic="wheel",
        outline_json=outline,
        scenes_json=scenes,
        facts_text=inputs["facts_text"],
    )

    # Instructions and repeated facts would become unsupported claims in review.
    assert [scene["narration"] for scene in scripts["scenes"]] == facts


def test_service_persists_raw_response_before_parse_error(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)

    service = StructuredTextGenerationService(provider=InvalidJsonProvider())

    with pytest.raises(GenerationError):
        service.generate_outline(
            topic="raw_error_demo",
            context_text="Raw error demo context.",
            facts_text="- fact_001: Raw error demo fact.",
        )

    raw_files = list(
        (
            output_dir
            / "raw_error_demo"
            / "text_generation"
            / "raw_responses"
            / "outline"
        ).glob("outline_*.txt")
    )
    assert raw_files
    assert raw_files[0].read_text(encoding="utf-8") == "not json"


def test_service_persists_http_envelope_before_provider_parse_error(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    response_body = b'{"unsupported":"provider envelope"}'

    class FakeHttpResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self, size: int = -1) -> bytes:
            return response_body if size < 0 else response_body[:size]

    provider = LocalHttpTextProvider(
        {
            "script": {
                "generation": {
                    "endpoint": "http://localhost:11434/api/generate",
                    "model": "llama3.1:8b",
                }
            }
        },
        urlopen=lambda request, timeout: FakeHttpResponse(),
    )
    service = StructuredTextGenerationService(provider=provider)

    with pytest.raises(GenerationError, match="missing text field"):
        service.generate_outline(
            topic="http_error_demo",
            context_text="HTTP error demo context.",
            facts_text="- fact_001: HTTP error demo fact.",
        )

    raw_files = list(
        (
            output_dir
            / "http_error_demo"
            / "text_generation"
            / "raw_responses"
            / "outline"
        ).glob("outline_*.txt")
    )
    assert len(raw_files) == 1
    assert raw_files[0].read_text(encoding="utf-8") == response_body.decode("utf-8")


class InvalidJsonProvider:
    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        return "not json"
