import json

import pytest

import core.production.content.text_generation.artifact_store as artifact_store
from core.service.provider_diagnostics_service import ProviderDiagnosticsService
from core.production.content.text_generation.providers import (
    local_http_provider,
)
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
    diagnostics = list(
        (text_dir / "provider_diagnostics" / "outline").glob("outline_*.json")
    )
    assert diagnostics
    assert list((text_dir / "raw_responses" / "scene_plan").glob("scene_plan_*.txt"))
    assert list(
        (text_dir / "raw_responses" / "scene_scripts").glob("scene_001_*.txt")
    )
    assert len(scene_scripts["scenes"]) == len(scenes["scenes"])

    listed = ProviderDiagnosticsService(output_dir).list_diagnostics("demo_topic")
    assert listed["diagnostics"]
    latest = listed["diagnostics"][0]["metadata"]
    assert latest["status"] == "succeeded"
    assert latest["provider"] == "mock"
    assert latest["prompt_sha256"]
    assert latest["raw_response_sha256"]
    assert latest["request"]["content_redacted"] is True
    assert latest["response"]["content_redacted"] is True
    assert latest["usage"]["estimated_total_tokens"] > 0
    assert latest["cost"]["source"] == "not_configured"


def test_provider_diagnostics_redact_request_and_response_metadata(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)

    service = StructuredTextGenerationService(
        provider=SensitiveMetadataProvider(),
        config={
            "script": {
                "generation": {
                    "cost": {
                        "input_per_1k_usd": 0.01,
                        "output_per_1k_usd": 0.02,
                    }
                }
            }
        },
    )

    service.generate_outline(
        topic="diagnostics_demo",
        context_text="Context that should not appear inside diagnostics metadata.",
        facts_text="- fact_001: Diagnostics demo fact.",
    )

    listed = ProviderDiagnosticsService(output_dir).list_diagnostics(
        "diagnostics_demo"
    )
    metadata = listed["diagnostics"][0]["metadata"]
    serialized = json.dumps(metadata, ensure_ascii=False)

    assert metadata["schema_version"] == 2
    assert metadata["interaction_id"]
    assert metadata["request_id"]
    assert metadata["request"]["request_id"] == metadata["request_id"]
    assert metadata["response"]["response_id"] == metadata["response_id"]
    assert metadata["request"]["metadata"]["authorization"] == "[REDACTED]"
    assert metadata["request"]["metadata"]["prompt"] == "[REDACTED]"
    assert (
        metadata["request"]["metadata"]["endpoint"]
        == "https://provider.test/generate?token=%5BREDACTED%5D&safe=1"
    )
    assert metadata["response"]["metadata"]["body"] == "[REDACTED]"
    assert metadata["usage"]["provider"]["prompt_tokens"] == 12
    assert metadata["cost"]["source"] == "configured_estimate"
    assert metadata["cost"]["estimated_usd"] is not None
    assert "super-secret-token" not in serialized
    assert "Context that should not appear" not in serialized
    assert "Private provider body" not in serialized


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
    diagnostic_files = list(
        (
            output_dir
            / "raw_error_demo"
            / "text_generation"
            / "provider_diagnostics"
            / "outline"
        ).glob("outline_*.json")
    )
    assert diagnostic_files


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

    monkeypatch.setattr(
        local_http_provider.urllib.request,
        "urlopen",
        lambda request, timeout: FakeHttpResponse(),
    )
    provider = LocalHttpTextProvider(
        {
            "script": {
                "generation": {
                    "endpoint": "http://localhost:11434/api/generate",
                    "model": "llama3.1:8b",
                }
            }
        }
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


class SensitiveMetadataProvider:
    model = "sensitive-model"

    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        self.last_request_metadata = {
            "authorization": "Bearer super-secret-token",
            "endpoint": "https://provider.test/generate?token=super-secret-token&safe=1",
            "prompt": prompt,
        }
        self.last_response_metadata = {
            "status_code": 200,
            "body": "Private provider body",
        }
        self.last_usage_metadata = {
            "prompt_tokens": 12,
            "completion_tokens": 8,
            "total_tokens": 20,
        }
        return json.dumps(
            {
                "topic": "diagnostics_demo",
                "title": "Diagnostics Demo",
                "language": "en",
                "target_duration_sec": 180,
                "style": "documentary",
                "sections": [
                    {
                        "id": "section_001",
                        "title": "Provider Section",
                        "purpose": "Test redacted provider diagnostics.",
                        "key_points": ["Diagnostics demo fact."],
                        "estimated_duration_sec": 180,
                    }
                ],
            }
        )
