"""Restrict provider requests to approved endpoint scopes."""

from __future__ import annotations

import json
import socket
import urllib.request
from pathlib import Path

import pytest
import yaml

from core.application.operator import OperatorSettingsService
from core.application.projects import ProjectService
from core.application.topic.topic_initializer import init_topic
from core.domain.config.generation_config import GenerationConfig
from core.infrastructure.network import (
    EndpointScope,
    open_provider_request,
    validate_runtime_endpoint,
)
from core.production.content.text_generation.providers import (
    RemoteHttpTextProvider,
    resolve_text_generation_provider_name,
)
from exceptions.validation import ValidationError


def test_generation_config_separates_local_and_remote_http() -> None:
    local = GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": "local_http",
                    "endpoint": "http://[::1]:11434/api/generate",
                }
            }
        }
    )
    remote = GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": "remote_http",
                    "endpoint": "https://provider.example/generate",
                    "remote_consent_host": "provider.example",
                }
            }
        }
    )

    assert local.script.generation.provider == "local_http"
    assert remote.script.generation.provider == "remote_http"


@pytest.mark.parametrize(
    ("provider", "endpoint", "consent", "message"),
    [
        ("local_http", "https://provider.example/generate", "", "loopback"),
        ("remote_http", "http://provider.example/generate", "provider.example", "https"),
        ("remote_http", "https://localhost/generate", "localhost", "loopback"),
        ("remote_http", "https://provider.example/generate", "", "explicit consent"),
        (
            "remote_http",
            "https://provider.example/generate",
            "other.example",
            "not provider.example",
        ),
        (
            "remote_http",
            "https://127.0.0.1/generate",
            "127.0.0.1",
            "loopback",
        ),
    ],
)
def test_provider_scope_rejects_confused_endpoint(
    provider: str,
    endpoint: str,
    consent: str,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        GenerationConfig.from_dict(
            {
                "script": {
                    "generation": {
                        "provider": provider,
                        "endpoint": endpoint,
                        "remote_consent_host": consent,
                    }
                }
            }
        )


def test_runtime_address_policy_rejects_dns_scope_changes() -> None:
    def private_resolver(hostname, port, *, type):
        return [(socket.AF_INET, type, 6, "", ("127.0.0.1", port))]

    def public_resolver(hostname, port, *, type):
        return [(socket.AF_INET, type, 6, "", ("93.184.216.34", port))]

    with pytest.raises(ConnectionError, match="non-public"):
        validate_runtime_endpoint(
            "https://provider.example/generate",
            scope=EndpointScope.REMOTE_HTTP,
            consent_host="provider.example",
            resolver=private_resolver,
        )
    with pytest.raises(ConnectionError, match="outside loopback"):
        validate_runtime_endpoint(
            "http://localhost:11434/generate",
            scope=EndpointScope.LOCAL_HTTP,
            resolver=public_resolver,
        )


def test_remote_provider_binds_consent_auth_and_final_redirect_host() -> None:
    captured = {}

    def resolver(hostname, port, *, type):
        assert hostname == "provider.example"
        return [(socket.AF_INET, type, 6, "", ("93.184.216.34", port))]

    def fake_urlopen(request, timeout):
        captured["request"] = request
        return FakeResponse(
            b'{"response":"{\\"topic\\":\\"demo\\"}"}',
            request.full_url,
        )

    config = {
        "script": {
            "generation": {
                "provider": "remote_http",
                "endpoint": "https://provider.example/generate",
                "remote_consent_host": "provider.example",
                "model": "remote-model",
            }
        }
    }
    provider = RemoteHttpTextProvider(
        config,
        api_key="remote-private",
        resolver=resolver,
        urlopen=fake_urlopen,
    )

    assert json.loads(
        provider.generate_text("Topic: Demo", purpose="outline")
    ) == {"topic": "demo"}
    assert captured["request"].headers["Authorization"] == (
        "Bearer remote-private"
    )
    assert resolve_text_generation_provider_name(config) == "remote_http"

    provider._urlopen = lambda request, timeout: FakeResponse(
        b'{"response":"ok"}',
        "https://other.example/redirected",
    )
    with pytest.raises(ValueError, match="consent is for provider.example"):
        provider.generate_text("Topic: Demo", purpose="outline")


def test_default_transport_disables_proxies_and_validates_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = {}

    class FakeOpener:
        def open(self, request, timeout):
            return FakeResponse(b'{"response":"ok"}', request.full_url)

    def fake_build_opener(*handlers):
        captured["handlers"] = handlers
        return FakeOpener()

    monkeypatch.setattr(urllib.request, "build_opener", fake_build_opener)
    request = urllib.request.Request(
        "http://127.0.0.1:11434/generate",
        data=b"{}",
        method="POST",
    )
    response = open_provider_request(
        request,
        timeout=1,
        scope=EndpointScope.LOCAL_HTTP,
        resolver=lambda hostname, port, *, type: [
            (socket.AF_INET, type, 6, "", ("127.0.0.1", port))
        ],
    )

    assert response.read() == b'{"response":"ok"}'
    proxy = next(
        handler
        for handler in captured["handlers"]
        if isinstance(handler, urllib.request.ProxyHandler)
    )
    assert proxy.proxies == {}


class FakeResponse:
    def __init__(self, body: bytes, final_url: str) -> None:
        self.body = body
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]

    def geturl(self) -> str:
        return self.final_url


def test_operator_remote_consent_is_bound_to_hostname(tmp_path) -> None:
    settings = OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "settings.json",
        secrets_path=tmp_path / "secrets.json",
    )

    with pytest.raises(ValidationError, match="explicit consent"):
        settings.update_settings(
            {
                "text_provider": "remote_http",
                "text_endpoint": "https://provider.example/generate",
            }
        )

    saved = settings.update_settings(
        {
            "text_provider": "remote_http",
            "text_endpoint": "https://provider.example/generate",
            "text_remote_consent": True,
        }
    )
    assert saved["provider_privacy"] == {
        "scope": "REMOTE_HTTP",
        "hostname": "provider.example",
        "remote_consent_required": True,
        "remote_consent_recorded": True,
        "proxies_allowed": False,
        "redirect_host_changes_allowed": False,
        "migration_required": False,
    }
    assert saved["pricing"]["text"]["status"] == "UNKNOWN"
    assert saved["pricing"]["text"]["amount_usd"] is None

    with pytest.raises(ValidationError, match="not other.example"):
        settings.update_settings(
            {"text_endpoint": "https://other.example/generate"}
        )


def test_legacy_remote_local_http_is_readable_but_blocked_for_migration(
    tmp_path: Path,
) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "text_provider": "local_http",
                "text_endpoint": "https://legacy.example/generate",
            }
        ),
        encoding="utf-8",
    )
    settings = OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=settings_path,
        secrets_path=tmp_path / "secrets.json",
    )

    snapshot = settings.get_settings()

    assert snapshot["provider_privacy"]["scope"] == "BLOCKED_LEGACY_REMOTE"
    assert snapshot["provider_privacy"]["migration_required"] is True
    assert snapshot["settings"]["text_provider"] == "local_http"


def test_project_legacy_remote_settings_can_be_explicitly_migrated(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    topics_file = tmp_path / "topics.yaml"
    topic_dir = init_topic(
        "legacy_remote",
        title="Legacy Remote",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    raw = yaml.safe_load((topic_dir / "config.yaml").read_text(encoding="utf-8"))
    raw["script"]["generation"].update(
        {
            "provider": "local_http",
            "endpoint": "https://legacy.example/generate",
            "model": "legacy-model",
        }
    )
    (topic_dir / "config.yaml").write_text(
        yaml.safe_dump(raw, sort_keys=False),
        encoding="utf-8",
    )
    projects = ProjectService(
        data_dir=data_dir,
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
        topics_file=topics_file,
    )

    blocked = projects.provider_settings("legacy_remote")
    assert blocked["provider"] == "local_http"
    assert blocked["privacy_migration_required"] is True
    assert blocked["remote_consent"] is False

    migrated = projects.update_provider_settings(
        "legacy_remote",
        language=blocked["language"],
        style=blocked["style"],
        tone=blocked["tone"],
        target_duration_sec=blocked["target_duration_sec"],
        provider="remote_http",
        model=blocked["model"],
        endpoint=blocked["endpoint"],
        timeout_sec=int(blocked["timeout_sec"]),
        temperature=float(blocked["temperature"]),
        retry_count=blocked["retry_count"],
        remote_consent=True,
    )
    assert migrated["provider"] == "remote_http"
    assert migrated["remote_consent_host"] == "legacy.example"
    assert migrated["privacy_migration_required"] is False
