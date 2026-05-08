import json
from pathlib import Path

import pytest

import core.production.content.text_generation.artifact_store as artifact_store
from core.domain.config.generation_config import GenerationConfig
from core.production.content.text_generation import StructuredTextGenerationService
from core.production.content.text_generation.providers import (
    LocalHttpTextProvider,
    MockTextProvider,
    create_text_generation_provider,
)


def test_mock_provider_is_deterministic_without_network():
    provider = MockTextProvider()
    prompt = "Topic: Demo Topic\n\nReturn JSON only."

    first = provider.generate_text(prompt, purpose="outline")
    second = provider.generate_text(prompt, purpose="outline")

    assert first == second
    assert json.loads(first)["topic"] == "demo_topic"


def test_mock_provider_can_use_service_response_factory():
    provider = MockTextProvider().with_response_factory(
        "outline",
        lambda: '{"topic": "factory_topic", "title": "Factory"}',
    )

    response = provider.generate_text("Topic: Ignored", purpose="outline")

    assert json.loads(response)["topic"] == "factory_topic"


def test_default_structured_text_provider_is_mock():
    provider = create_text_generation_provider()

    assert isinstance(provider, MockTextProvider)


def test_local_http_provider_constructs_from_script_generation_config():
    config = {
        "script": {
            "generation": {
                "provider": "local_http",
                "endpoint": "http://localhost:11434/api/generate",
                "model": "llama3.1:8b",
                "timeout_sec": 5,
                "temperature": 0.2,
            }
        }
    }

    provider = create_text_generation_provider(config)

    assert isinstance(provider, LocalHttpTextProvider)
    assert provider.endpoint == "http://localhost:11434/api/generate"
    assert provider.model == "llama3.1:8b"
    assert provider.timeout_sec == 5
    assert provider.temperature == 0.2
    assert provider.last_raw_response is None


def test_generation_config_accepts_script_generation_config():
    config = GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": "local_http",
                    "endpoint": "http://localhost:11434/api/generate",
                    "model": "llama3.1:8b",
                    "timeout_sec": 5,
                    "temperature": 0.2,
                }
            }
        }
    )

    assert config.script.generation.provider == "local_http"
    assert config.script.generation.model == "llama3.1:8b"


def test_service_uses_injected_provider_without_network(monkeypatch):
    output_dir = Path("output") / ".test_text_generation_provider"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)

    provider = FakeProvider()
    service = StructuredTextGenerationService(provider=provider)

    outline = service.generate_outline(
        topic="provider_demo",
        context_text="Provider demo context.",
        facts_text="- fact_001: Provider demo fact.",
    )

    assert outline["topic"] == "provider_demo"
    assert provider.calls == ["outline"]
    assert list(
        (output_dir / "provider_demo" / "text_generation" / "prompts").glob(
            "outline_*.txt"
        )
    )


def test_unknown_structured_text_provider_is_rejected():
    with pytest.raises(ValueError, match="script.generation.provider"):
        create_text_generation_provider(
            {"script": {"generation": {"provider": "openai"}}}
        )


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        self.calls.append(purpose)
        assert "Topic: provider_demo" in prompt
        return json.dumps(
            {
                "topic": "provider_demo",
                "title": "Provider Demo",
                "language": "en",
                "target_duration_sec": 180,
                "style": "documentary",
                "sections": [
                    {
                        "id": "section_001",
                        "title": "Provider Section",
                        "purpose": "Test provider abstraction.",
                        "key_points": ["Provider demo fact."],
                        "estimated_duration_sec": 180,
                    }
                ],
            }
        )
