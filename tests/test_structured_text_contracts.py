"""Validate the documents exchanged between structured text stages."""

import json

import pytest

import core.production.content.text_generation.artifact_store as artifact_store
from core.domain.config.generation_config import GenerationConfig
from core.production.content.text_generation.generation_service import (
    StructuredTextGenerationService,
)
from core.production.content.text_generation.models import (
    OutlineDocument,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.validators import (
    validate_outline,
    validate_scene_scripts_against_plan,
    validate_scenes_against_outline,
)
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError


def test_outline_requires_complete_document_fields():
    data = _outline()
    data["title"] = ""

    with pytest.raises(ValidationError, match="outline title"):
        validate_outline(OutlineDocument.from_dict(data), expected_topic="demo")


def test_scene_plan_must_cover_known_outline_sections_in_order():
    outline = OutlineDocument.from_dict(_outline(section_count=2))
    unknown = _scenes(section_count=2)
    unknown["scenes"][1]["section_id"] = "section_999"

    with pytest.raises(ValidationError, match="unknown outline section"):
        validate_scenes_against_outline(
            ScenesDocument.from_dict(unknown),
            outline,
        )

    reversed_plan = _scenes(section_count=2)
    reversed_plan["scenes"][0]["section_id"] = "section_002"
    reversed_plan["scenes"][1]["section_id"] = "section_001"

    with pytest.raises(ValidationError, match="outline section order"):
        validate_scenes_against_outline(
            ScenesDocument.from_dict(reversed_plan),
            outline,
        )


def test_scene_scripts_must_match_plan_ids_exactly():
    scenes = ScenesDocument.from_dict(_scenes(section_count=2))
    scripts = _scene_scripts(scene_count=2)
    scripts["scenes"][1]["id"] = "scene_999"

    with pytest.raises(ValidationError, match="must match scene plan order"):
        validate_scene_scripts_against_plan(
            SceneScriptsDocument.from_dict(scripts),
            scenes,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("title", "Changed title", "title does not match"),
        ("estimated_duration_sec", 61, "duration does not match"),
    ],
)
def test_scene_scripts_must_preserve_plan_title_and_duration(
    field,
    value,
    message,
):
    scenes = ScenesDocument.from_dict(_scenes())
    scripts_data = _scene_scripts(scene_count=1)
    scripts_data["scenes"][0][field] = value

    with pytest.raises(ValidationError, match=message):
        validate_scene_scripts_against_plan(
            SceneScriptsDocument.from_dict(scripts_data),
            scenes,
        )


def test_service_reports_invalid_model_fields_as_controlled_generation_error(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    response = _outline()
    response["target_duration_sec"] = "not-an-integer"
    service = StructuredTextGenerationService(
        provider=StaticProvider(json.dumps(response))
    )

    with pytest.raises(GenerationError, match="invalid fields"):
        service.generate_outline(
            topic="demo",
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", 123),
        ("target_duration_sec", True),
    ],
)
def test_service_does_not_coerce_incompatible_json_types(
    tmp_path,
    monkeypatch,
    field,
    value,
):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    response = _outline()
    response[field] = value
    service = StructuredTextGenerationService(
        provider=StaticProvider(json.dumps(response))
    )

    with pytest.raises(GenerationError, match="invalid fields"):
        service.generate_outline(
            topic="demo",
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )


def test_model_does_not_coerce_non_string_list_items():
    response = _outline()
    response["sections"][0]["key_points"] = ["Fact.", 123]

    with pytest.raises(TypeError, match="list of strings"):
        OutlineDocument.from_dict(response)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda response: response.update({"summary": "extra"}),
            "unknown outline fields: summary",
        ),
        (
            lambda response: response["sections"][0].update(
                {"source_url": "https://example.test"}
            ),
            "unknown outline section fields: source_url",
        ),
    ],
)
def test_service_rejects_unknown_generated_fields(
    tmp_path,
    monkeypatch,
    mutate,
    message,
):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    response = _outline()
    mutate(response)
    service = StructuredTextGenerationService(
        provider=StaticProvider(json.dumps(response))
    )

    with pytest.raises(GenerationError, match=message):
        service.generate_outline(
            topic="demo",
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )


def test_service_rejects_wrong_scene_id_before_selected_publication(
    tmp_path,
    monkeypatch,
):
    output_root = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    provider = SequenceProvider(
        [
            _single_scene_script("scene_001"),
            _single_scene_script("scene_999"),
        ]
    )
    service = StructuredTextGenerationService(provider=provider)

    with pytest.raises(GenerationError, match="does not match 'scene_002'"):
        service.generate_scene_scripts(
            topic="demo",
            outline_json=_outline(section_count=2),
            scenes_json=_scenes(section_count=2),
            facts_text="- fact_001: Context.",
        )

    text_root = output_root / "demo" / "text_generation"
    assert not (text_root / "scene_scripts_selected.json").exists()
    assert len(list((text_root / "raw_responses" / "scene_scripts").glob("*.txt"))) == 2


def test_service_computes_word_count_instead_of_trusting_provider(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    response = _single_scene_script("scene_001")
    response["word_count"] = 999
    service = StructuredTextGenerationService(
        provider=StaticProvider(json.dumps(response))
    )

    result = service.generate_scene_scripts(
        topic="demo",
        outline_json=_outline(),
        scenes_json=_scenes(),
        facts_text="- fact_001: Context.",
    )

    narration = result["scenes"][0]["narration"]
    assert result["scenes"][0]["word_count"] == len(narration.split())


@pytest.mark.parametrize(
    ("script_config", "message"),
    [
        (
            {"scene_mode": "fixed", "fixed_scene_count": 3, "max_scenes": 5},
            "fixed_scene_count: expected 3, got 2",
        ),
        (
            {"scene_mode": "auto", "max_scenes": 1},
            "max_scenes is 1",
        ),
    ],
)
def test_service_enforces_configured_scene_count_contract(
    tmp_path,
    monkeypatch,
    script_config,
    message,
):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    config = GenerationConfig.from_dict({"script": script_config})
    service = StructuredTextGenerationService(
        config=config,
        provider=StaticProvider(json.dumps(_scenes(section_count=2))),
    )

    with pytest.raises(GenerationError, match=message):
        service.generate_scene_plan(
            topic="demo",
            outline_json=_outline(section_count=2),
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )


def test_mock_service_honors_fixed_scene_count(tmp_path, monkeypatch):
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", tmp_path / "output")
    config = GenerationConfig.from_dict(
        {
            "script": {
                "scene_mode": "fixed",
                "fixed_scene_count": 4,
                "max_scenes": 5,
            }
        }
    )
    service = StructuredTextGenerationService(mock=True, config=config)

    result = service.generate_scene_plan(
        topic="demo",
        outline_json=_outline(section_count=2),
        context_text="Context.",
        facts_text="- fact_001: Context.",
    )

    assert len(result["scenes"]) == 4
    assert [scene["section_id"] for scene in result["scenes"]] == [
        "section_001",
        "section_001",
        "section_002",
        "section_002",
    ]


def test_fixed_scene_count_cannot_exceed_max_scenes():
    with pytest.raises(ValueError, match="fixed_scene_count must be <="):
        GenerationConfig.from_dict(
            {
                "script": {
                    "scene_mode": "fixed",
                    "fixed_scene_count": 6,
                    "max_scenes": 5,
                }
            }
        )


class StaticProvider:
    def __init__(self, response: str):
        self.response = response

    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        return self.response


class SequenceProvider:
    def __init__(self, responses: list[dict]):
        self.responses = list(responses)

    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        return json.dumps(self.responses.pop(0))


def _outline(*, section_count: int = 1) -> dict:
    return {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 120,
        "style": "documentary",
        "sections": [
            {
                "id": f"section_{index:03d}",
                "title": f"Section {index}",
                "purpose": f"Explain section {index}.",
                "key_points": [f"Fact {index}."],
                "estimated_duration_sec": 60,
            }
            for index in range(1, section_count + 1)
        ],
    }


def _scenes(*, section_count: int = 1) -> dict:
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": f"scene_{index:03d}",
                "section_id": f"section_{index:03d}",
                "order": index,
                "title": f"Scene {index}",
                "narration_goal": f"Explain fact {index}.",
                "narration": "",
                "duration_sec_estimate": 60,
                "visual_summary": f"Visual {index}.",
                "mood": "documentary",
                "image_count": 1,
                "fact_claim_ids": [],
                "status": "planned",
            }
            for index in range(1, section_count + 1)
        ],
    }


def _scene_scripts(*, scene_count: int) -> dict:
    return {
        "topic": "demo",
        "scenes": [
            _single_scene_script(f"scene_{index:03d}")
            for index in range(1, scene_count + 1)
        ],
    }


def _single_scene_script(scene_id: str) -> dict:
    narration = "A stable narration with enough words for validation."
    scene_number = int(scene_id.rsplit("_", 1)[-1])
    return {
        "id": scene_id,
        "title": f"Scene {scene_number}",
        "narration": narration,
        "word_count": len(narration.split()),
        "estimated_duration_sec": 60,
        "status": "written",
    }
