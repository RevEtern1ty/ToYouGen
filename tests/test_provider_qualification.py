"""Exercise provider qualification with deterministic responses."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from core.application.operator import (
    OperatorSettingsService,
    ProviderQualificationService,
)
from core.application.operator.provider_qualification_service import (
    LIVE_CANARY_AUTHORIZATION,
    PROVIDER_FAULT_CASES,
)
from exceptions.validation import ValidationError


NOW = datetime(2026, 8, 1, 12, 0, tzinfo=timezone.utc)


def _settings(tmp_path: Path) -> OperatorSettingsService:
    return OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "settings.json",
        secrets_path=tmp_path / "secrets.json",
    )


def test_qualification_snapshot_never_invents_live_evidence(tmp_path: Path) -> None:
    service = ProviderQualificationService(
        _settings(tmp_path),
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
    )

    snapshot = service.snapshot()
    providers = {item["kind"]: item for item in snapshot["providers"]}

    assert snapshot["live_calls_automatic"] is False
    assert providers["text"]["state"] == "QUALIFIED"
    assert providers["text"]["evidence"] == {
        "mode": "DETERMINISTIC_OFFLINE",
        "live_call_performed": False,
    }
    assert providers["tts"]["state"] == "NOT_CONFIGURED"
    assert not (tmp_path / "qualification.json").exists()


def test_fake_fault_contract_is_complete_persisted_and_offline(
    tmp_path: Path,
) -> None:
    service = ProviderQualificationService(
        _settings(tmp_path),
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
    )
    outcomes = {case: True for case in PROVIDER_FAULT_CASES}

    evidence = service.record_fake_fault_contract("openai", outcomes)

    assert evidence["status"] == "VERIFIED"
    assert evidence["live_call_performed"] is False
    assert evidence["cases"] == sorted(PROVIDER_FAULT_CASES)
    assert service.snapshot()["adapter_contracts"]["openai"] == evidence

    incomplete = dict(outcomes)
    incomplete.pop("cancelled")
    with pytest.raises(ValidationError, match="matrix mismatch"):
        service.record_fake_fault_contract("openai", incomplete)


def test_live_canary_requires_authorization_configuration_and_cost_cap(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    settings.update_settings(
        {
            "text_provider": "local_http",
            "text_endpoint": "http://127.0.0.1:11434/generate",
            "text_model": "local-model",
        }
    )
    calls = []
    service = ProviderQualificationService(
        settings,
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
        live_runner=lambda request: calls.append(request) or {
            "success": True,
            "actual_cost_usd": 0.0,
            "request_id": "local-contract",
        },
    )

    assert service.snapshot()["providers"][0]["state"] == "NOT_TESTED"
    with pytest.raises(ValidationError, match="authorization phrase"):
        service.run_live_canary(
            "text",
            authorization="yes",
            max_cost_usd=0.01,
        )
    with pytest.raises(ValidationError, match="at most 10"):
        service.run_live_canary(
            "text",
            authorization=LIVE_CANARY_AUTHORIZATION,
            max_cost_usd=11,
        )
    assert calls == []

    evidence = service.run_live_canary(
        "text",
        authorization=LIVE_CANARY_AUTHORIZATION,
        max_cost_usd=0.01,
    )

    assert len(calls) == 1
    assert calls[0]["max_cost_usd"] == 0.01
    assert "secret" not in json.dumps(calls[0]).casefold()
    assert evidence["state"] == "QUALIFIED"
    assert evidence["actual_cost_usd"] == 0.0
    assert service.snapshot()["providers"][0]["state"] == "QUALIFIED"


def test_qualification_becomes_stale_then_expired(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.update_settings(
        {
            "text_provider": "local_http",
            "text_endpoint": "http://localhost:11434/generate",
            "text_model": "model-a",
        }
    )
    store = tmp_path / "qualification.json"
    service = ProviderQualificationService(
        settings,
        store_path=store,
        now=lambda: NOW,
        live_runner=lambda request: {
            "success": True,
            "actual_cost_usd": 0.0,
        },
    )
    service.run_live_canary(
        "text",
        authorization=LIVE_CANARY_AUTHORIZATION,
        max_cost_usd=0.01,
    )

    expired = ProviderQualificationService(
        settings,
        store_path=store,
        now=lambda: NOW + timedelta(days=31),
    )
    assert expired.snapshot()["providers"][0]["state"] == "EXPIRED"

    settings.update_settings({"text_model": "model-b"})
    assert service.snapshot()["providers"][0]["state"] == "STALE"


def test_remote_provider_without_secret_is_not_configured(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.update_settings(
        {
            "text_provider": "openai",
            "text_endpoint": "https://api.openai.com/v1/responses",
            "text_model": "gpt-5.6-sol",
            "text_remote_consent": True,
        }
    )
    service = ProviderQualificationService(
        settings,
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
    )

    text = service.snapshot()["providers"][0]
    assert text["provider"] == "openai"
    assert text["configured"] is False
    assert text["state"] == "NOT_CONFIGURED"


def test_live_result_cannot_exceed_authorized_cost(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.update_settings(
        {
            "text_provider": "local_http",
            "text_endpoint": "http://127.0.0.1:11434/generate",
        }
    )
    service = ProviderQualificationService(
        settings,
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
        live_runner=lambda request: {
            "success": True,
            "actual_cost_usd": 0.02,
        },
    )

    with pytest.raises(ValidationError, match="cost cap"):
        service.run_live_canary(
            "text",
            authorization=LIVE_CANARY_AUTHORIZATION,
            max_cost_usd=0.01,
        )
    assert not (tmp_path / "qualification.json").exists()


def test_cancelled_canary_never_reaches_provider_runner(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.update_settings(
        {
            "text_provider": "local_http",
            "text_endpoint": "http://127.0.0.1:11434/generate",
        }
    )
    calls = []
    service = ProviderQualificationService(
        settings,
        store_path=tmp_path / "qualification.json",
        now=lambda: NOW,
        live_runner=lambda request: calls.append(request) or {"success": True},
    )

    result = service.run_live_canary(
        "text",
        authorization=LIVE_CANARY_AUTHORIZATION,
        max_cost_usd=0.01,
        cancel_requested=lambda: True,
    )

    assert result["state"] == "CANCELLED"
    assert result["live_call_performed"] is False
    assert calls == []
