import io
import json
import urllib.error

import pytest

import core.production.content.text_generation.artifact_store as artifact_store
from core.production.content.text_generation.providers import (
    local_http_provider,
)
from core.domain.config.generation_config import GenerationConfig
from core.production.content.text_generation import StructuredTextGenerationService
from core.production.content.text_generation.providers import (
    LocalHttpTextProvider,
    MockTextProvider,
    create_text_generation_provider,
)
from exceptions.generation import GenerationError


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


def test_explicit_mock_mode_selects_mock_provider():
    provider = create_text_generation_provider(mock=True)

    assert isinstance(provider, MockTextProvider)


def test_default_real_mode_rejects_implicit_mock_provider():
    with pytest.raises(ValueError, match="REAL mode cannot use"):
        create_text_generation_provider()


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


@pytest.mark.parametrize(
    ("endpoint", "message"),
    [
        ("file:///tmp/model", "must use http or https"),
        ("localhost:11434/api/generate", "must use http or https"),
        ("http:///api/generate", "must include a valid host"),
        (
            "http://user:secret@localhost:11434/api/generate",
            "must not include credentials",
        ),
        (
            "http://localhost:11434/api/generate#debug",
            "must not include a fragment",
        ),
        ("http://localhost:not-a-port/api/generate", "must be a valid"),
    ],
)
def test_local_http_provider_rejects_invalid_endpoint(endpoint, message):
    config = _local_http_config()
    config["script"]["generation"]["endpoint"] = endpoint

    with pytest.raises(ValueError, match=message):
        LocalHttpTextProvider(config)


def test_local_http_provider_accepts_https_endpoint_and_trims_whitespace():
    config = _local_http_config()
    config["script"]["generation"]["endpoint"] = (
        "  https://localhost:11434/api/generate?format=json  "
    )

    provider = LocalHttpTextProvider(config)

    assert provider.endpoint == "https://localhost:11434/api/generate?format=json"


def test_local_http_provider_posts_expected_ollama_payload(monkeypatch):
    provider = LocalHttpTextProvider(_local_http_config())
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeHttpResponse(b'{"response":"{\\"topic\\":\\"demo\\"}"}')

    monkeypatch.setattr(local_http_provider.urllib.request, "urlopen", fake_urlopen)

    response = provider.generate_text("Topic: Demo", purpose="outline")

    request = captured["request"]
    payload = json.loads(request.data.decode("utf-8"))
    assert request.full_url == "http://localhost:11434/api/generate"
    assert request.get_method() == "POST"
    assert request.headers["Content-type"] == "application/json"
    assert captured["timeout"] == 5
    assert payload == {
        "model": "llama3.1:8b",
        "prompt": "Topic: Demo",
        "stream": False,
        "options": {"temperature": 0.2},
        "metadata": {"purpose": "outline"},
    }
    assert response == '{"topic":"demo"}'
    assert provider.last_raw_response == '{"response":"{\\"topic\\":\\"demo\\"}"}'


def test_local_http_provider_exposes_safe_diagnostic_metadata(monkeypatch):
    provider = LocalHttpTextProvider(_local_http_config())
    body = (
        b'{"response":"{\\"topic\\":\\"demo\\"}",'
        b'"prompt_eval_count":11,'
        b'"eval_count":7,'
        b'"prompt_eval_duration":100,'
        b'"eval_duration":200,'
        b'"total_duration":300}'
    )

    monkeypatch.setattr(
        local_http_provider.urllib.request,
        "urlopen",
        lambda request, timeout: FakeHttpResponse(
            body,
            status=200,
            headers={"Content-Type": "application/json"},
        ),
    )

    provider.generate_text("Topic: Demo", purpose="outline")

    assert "prompt" not in provider.last_request_metadata
    assert provider.last_request_metadata["endpoint"] == (
        "http://localhost:11434/api/generate"
    )
    assert provider.last_request_metadata["prompt_chars"] == len("Topic: Demo")
    assert provider.last_response_metadata == {
        "response_bytes": len(body),
        "status_code": 200,
        "content_type": "application/json",
    }
    assert provider.last_usage_metadata == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "prompt_eval_duration_ns": 100,
        "completion_duration_ns": 200,
        "total_duration_ns": 300,
        "total_tokens": 18,
    }


def test_local_http_provider_resets_raw_response_before_transport_error(monkeypatch):
    provider = LocalHttpTextProvider(_local_http_config())
    provider.last_raw_response = "stale response"

    def fail_urlopen(request, timeout):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(local_http_provider.urllib.request, "urlopen", fail_urlopen)

    with pytest.raises(ConnectionError, match="unavailable"):
        provider.generate_text("Topic: Demo", purpose="outline")

    assert provider.last_raw_response is None


def test_local_http_provider_rejects_oversized_response_with_diagnostic(
    monkeypatch,
):
    provider = LocalHttpTextProvider(_local_http_config())
    monkeypatch.setattr(local_http_provider, "MAX_RESPONSE_BYTES", 16)
    body = b'{"response":"' + (b"x" * 32) + b'"}'
    monkeypatch.setattr(
        local_http_provider.urllib.request,
        "urlopen",
        lambda request, timeout: FakeHttpResponse(body),
    )

    with pytest.raises(ValueError, match="response exceeds 16 bytes"):
        provider.generate_text("Topic: Demo", purpose="outline")

    assert provider.last_raw_response is not None
    assert provider.last_raw_response.startswith(body[:16].decode("utf-8"))
    assert provider.last_raw_response.endswith("[truncated after 16 bytes]")


def test_service_persists_oversized_response_diagnostic(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(local_http_provider, "MAX_RESPONSE_BYTES", 16)
    body = b'{"response":"' + (b"x" * 32) + b'"}'
    monkeypatch.setattr(
        local_http_provider.urllib.request,
        "urlopen",
        lambda request, timeout: FakeHttpResponse(body),
    )
    service = StructuredTextGenerationService(
        provider=LocalHttpTextProvider(_local_http_config())
    )

    with pytest.raises(GenerationError, match="response exceeds 16 bytes"):
        service.generate_outline(
            topic="oversized_demo",
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )

    raw_files = list(
        (
            output_root
            / "oversized_demo"
            / "text_generation"
            / "raw_responses"
            / "outline"
        ).glob("outline_*.txt")
    )
    assert len(raw_files) == 1
    assert raw_files[0].read_text(encoding="utf-8").endswith(
        "[truncated after 16 bytes]"
    )


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(400, ValueError), (429, ConnectionError), (500, ConnectionError)],
)
def test_local_http_provider_preserves_http_error_body(
    monkeypatch,
    status,
    error_type,
):
    provider = LocalHttpTextProvider(_local_http_config())
    body = b'{"error":"model rejected request"}'

    def fail_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            status,
            "provider error",
            hdrs=None,
            fp=io.BytesIO(body),
        )

    monkeypatch.setattr(local_http_provider.urllib.request, "urlopen", fail_urlopen)

    with pytest.raises(error_type, match=f"HTTP {status}"):
        provider.generate_text("Topic: Demo", purpose="outline")

    assert provider.last_raw_response == body.decode("utf-8")


def test_service_persists_http_error_body_before_failure(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    provider = LocalHttpTextProvider(_local_http_config())
    body = b'{"error":"request rejected with diagnostics"}'

    def fail_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            400,
            "bad request",
            hdrs=None,
            fp=io.BytesIO(body),
        )

    monkeypatch.setattr(local_http_provider.urllib.request, "urlopen", fail_urlopen)
    service = StructuredTextGenerationService(provider=provider)

    with pytest.raises(GenerationError, match="HTTP 400"):
        service.generate_outline(
            topic="http_400_demo",
            context_text="Context.",
            facts_text="- fact_001: Context.",
        )

    raw_files = list(
        (
            output_root
            / "http_400_demo"
            / "text_generation"
            / "raw_responses"
            / "outline"
        ).glob("outline_*.txt")
    )
    assert len(raw_files) == 1
    assert raw_files[0].read_bytes() == body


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


def test_generation_config_rejects_non_http_provider_endpoint():
    with pytest.raises(ValueError, match="must use http or https"):
        GenerationConfig.from_dict(
            {
                "script": {
                    "generation": {
                        "provider": "local_http",
                        "endpoint": "file:///tmp/provider.json",
                    }
                }
            }
        )


def test_service_uses_injected_provider_without_network(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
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


def _local_http_config() -> dict:
    return {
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


class FakeHttpResponse:
    def __init__(
        self,
        body: bytes,
        *,
        status: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.body = body
        self.status = status
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]
