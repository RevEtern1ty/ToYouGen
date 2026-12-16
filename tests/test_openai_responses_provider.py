"""Check OpenAI request construction and the optional live smoke test."""

import io
import json
import os
import urllib.error
from datetime import date

import pytest

from core.production.content.text_generation import (
    StructuredTextGenerationService,
)
from core.production.content.text_generation.providers import (
    OpenAIResponsesTextProvider,
    ProviderError,
    TextProviderRequest,
    TextProviderResponse,
    TextProviderUsage,
    create_text_generation_provider,
)
from core.production.content.text_generation.schemas import OUTLINE_SCHEMA
from core.domain.pricing import DEFAULT_PRICING_PATH, PricingCatalog


def test_openai_provider_posts_separated_messages_schema_and_auth():
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse(
            {
                "id": "resp_123",
                "model": "gpt-5.6-sol",
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": '{"topic":"demo"}',
                            }
                        ],
                    }
                ],
                "usage": {
                    "input_tokens": 100,
                    "input_tokens_details": {"cached_tokens": 20},
                    "output_tokens": 50,
                    "total_tokens": 150,
                },
            },
            headers={"x-request-id": "req_123"},
        )

    clock = iter([10.0, 10.25])
    provider = OpenAIResponsesTextProvider(
        _config(),
        api_key="sk-private",
        urlopen=fake_urlopen,
        monotonic=lambda: next(clock),
        resolver=_public_resolver,
        pricing_catalog=_pricing_catalog(),
    )
    response = provider.generate(_request())

    request = captured["request"]
    payload = json.loads(request.data.decode("utf-8"))
    assert request.full_url == "https://api.openai.com/v1/responses"
    assert request.headers["Authorization"] == "Bearer sk-private"
    assert captured["timeout"] == 12
    assert payload["input"] == [
        {
            "role": "system",
            "content": [{"type": "input_text", "text": "System rules."}],
        },
        {
            "role": "user",
            "content": [{"type": "input_text", "text": "User task."}],
        },
    ]
    assert payload["text"]["format"] == {
        "type": "json_schema",
        "name": "toyougen_outline",
        "strict": True,
        "schema": OUTLINE_SCHEMA,
    }
    assert payload["store"] is False
    assert payload["metadata"] == {"purpose": "outline", "topic": "demo"}
    assert "sk-private" not in json.dumps(payload)
    assert response.text == '{"topic":"demo"}'
    assert response.request_id == "req_123"
    assert response.response_id == "resp_123"
    assert response.elapsed_ms == 250
    assert response.usage == TextProviderUsage(100, 20, 50, 150)
    assert response.estimated_cost_usd == 0.00191
    assert response.cost_estimate["status"] == "CURRENT"
    assert response.cost_estimate["catalog_version"] == "2026-12-16.1"


def test_openai_provider_retries_429_using_retry_after():
    calls = []
    sleeps = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "rate limited",
                hdrs={"Retry-After": "1.5", "x-request-id": "req_rate"},
                fp=io.BytesIO(
                    b'{"error":{"type":"rate_limit_error","message":"slow down"}}'
                ),
            )
        return FakeResponse(
            {"id": "resp_ok", "output_text": '{"topic":"demo"}'},
        )

    provider = OpenAIResponsesTextProvider(
        _config(retry_count=1),
        api_key="sk-private",
        urlopen=fake_urlopen,
        sleep=sleeps.append,
        resolver=_public_resolver,
        pricing_catalog=_pricing_catalog(),
    )

    response = provider.generate(_request())

    assert response.attempt_count == 2
    assert len(calls) == 2
    assert sleeps == [1.5]


def test_openai_provider_does_not_retry_quota_and_redacts_secret():
    secret = "sk-do-not-persist"
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        raise urllib.error.HTTPError(
            request.full_url,
            429,
            "quota",
            hdrs={"x-request-id": "req_quota"},
            fp=io.BytesIO(
                json.dumps(
                    {
                        "error": {
                            "type": "insufficient_quota",
                            "message": f"quota exhausted for {secret}",
                        }
                    }
                ).encode("utf-8")
            ),
        )

    provider = OpenAIResponsesTextProvider(
        _config(retry_count=3),
        api_key=secret,
        urlopen=fake_urlopen,
        resolver=_public_resolver,
        pricing_catalog=_pricing_catalog(),
    )

    with pytest.raises(ProviderError) as captured:
        provider.generate(_request())

    assert captured.value.code == "insufficient_quota"
    assert captured.value.retryable is False
    assert captured.value.request_id == "req_quota"
    assert len(calls) == 1
    assert secret not in str(captured.value)
    assert secret not in (provider.last_raw_response or "")
    assert "[REDACTED]" in (provider.last_raw_response or "")


def test_openai_factory_uses_environment_secret(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-environment")

    provider = create_text_generation_provider(_config())

    assert isinstance(provider, OpenAIResponsesTextProvider)
    assert repr(provider.__dict__).find("sk-environment") >= 0
    assert "sk-environment" not in repr(provider)


def test_openai_provider_rejects_wrong_content_type():
    provider = OpenAIResponsesTextProvider(
        _config(retry_count=0),
        api_key="sk-private",
        urlopen=lambda request, timeout: FakeResponse(
            {"output_text": "not-json-content-type"},
            headers={"content-type": "text/html"},
        ),
        resolver=_public_resolver,
        pricing_catalog=_pricing_catalog(),
    )

    with pytest.raises(ProviderError) as captured:
        provider.generate(_request())

    assert captured.value.code == "wrong_content_type"
    assert provider.last_raw_response is not None


def test_service_schema_retry_persists_each_raw_response_and_call(tmp_path):
    output_dir = tmp_path / "output"
    provider = RepairingTypedProvider()
    service = StructuredTextGenerationService(
        provider=provider,
        config=_config(retry_count=1),
        data_dir=tmp_path / "data",
        output_dir=output_dir,
    )

    outline = service.generate_outline(
        topic="demo",
        context_text="Context.",
        facts_text="- fact_001: Evidence.",
    )

    assert outline["topic"] == "demo"
    assert len(provider.requests) == 2
    first, second = provider.requests
    assert first.system_message == second.system_message
    assert first.user_message != second.user_message
    assert "previous response was rejected" in second.user_message
    assert first.response_schema == OUTLINE_SCHEMA
    raw_dir = output_dir / "demo" / "text_generation" / "raw_responses" / "outline"
    calls_dir = output_dir / "demo" / "text_generation" / "provider_calls" / "outline"
    assert len(list(raw_dir.glob("*.txt"))) == 2
    assert len(list(calls_dir.glob("*.json"))) == 2


@pytest.mark.skipif(
    os.environ.get("TOYOUGEN_OPENAI_SMOKE") != "1"
    or not os.environ.get("OPENAI_API_KEY"),
    reason="paid OpenAI smoke is explicitly opt-in",
)
def test_openai_paid_smoke_opt_in_only():
    provider = OpenAIResponsesTextProvider(_config(retry_count=0))
    response = provider.generate(
        TextProviderRequest(
            system_message="Return JSON only.",
            user_message='Return exactly {"ok": true}.',
            purpose="smoke",
            model="gpt-5.6-sol",
            timeout_sec=30,
            temperature=0,
            response_schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["ok"],
                "properties": {"ok": {"type": "boolean"}},
            },
        )
    )

    assert json.loads(response.text) == {"ok": True}


class FakeResponse:
    def __init__(self, payload, *, headers=None):
        self.body = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


class RepairingTypedProvider:
    name = "openai"
    model = "gpt-5.6-sol"
    timeout_sec = 12
    temperature = 0.2

    def __init__(self):
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        if len(self.requests) == 1:
            text = '{"topic":"demo"}'
        else:
            text = json.dumps(
                {
                    "topic": "demo",
                    "title": "Demo",
                    "language": "en",
                    "target_duration_sec": 180,
                    "style": "documentary",
                    "sections": [
                        {
                            "id": "section_001",
                            "title": "Opening",
                            "purpose": "Introduce the evidence.",
                            "key_points": ["Evidence."],
                            "estimated_duration_sec": 180,
                        }
                    ],
                }
            )
        return TextProviderResponse(
            text=text,
            provider="openai",
            model=self.model,
            elapsed_ms=10,
            attempt_count=1,
            raw_response=text,
            response_id=f"resp_{len(self.requests)}",
        )


def _request():
    return TextProviderRequest(
        system_message="System rules.",
        user_message="User task.",
        purpose="outline",
        model="gpt-5.6-sol",
        timeout_sec=12,
        temperature=0.2,
        response_schema=OUTLINE_SCHEMA,
        metadata={"topic": "demo", "api_key": "must-not-forward"},
    )


def _config(*, retry_count=2):
    return {
        "script": {
            "generation": {
                "provider": "openai",
                "endpoint": "https://api.openai.com/v1/responses",
                "model": "gpt-5.6-sol",
                "timeout_sec": 12,
                "temperature": 0.2,
                "remote_consent_host": "api.openai.com",
            }
        },
        "pipeline": {"retry_count": retry_count},
    }


def _public_resolver(hostname, port, *, type):
    assert hostname == "api.openai.com"
    return [(2, type, 6, "", ("93.184.216.34", port))]


def _pricing_catalog():
    return PricingCatalog.from_path(
        DEFAULT_PRICING_PATH,
        today=lambda: date(2026, 12, 16),
    )
