"""Verify platform credential storage, account binding and migration."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from core.application.operator import OperatorSettingsService
from core.infrastructure.security.platform_secret_store import (
    PORTABLE_PLAINTEXT_BACKEND,
    WINDOWS_DPAPI_BACKEND,
    PlatformSecretStore,
)
from exceptions.validation import ValidationError


FIELDS = frozenset({"text_api_key", "tts_api_key"})


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI contract")
def test_windows_secret_store_encrypts_updates_and_deletes(tmp_path: Path) -> None:
    path = tmp_path / "secrets" / "secrets.json"
    store = PlatformSecretStore(path, allowed_fields=FIELDS)

    store.update(
        {
            "text_api_key": "private-text-value",
            "tts_api_key": "private-tts-value",
        }
    )

    raw = path.read_text(encoding="utf-8")
    document = json.loads(raw)
    assert document["backend"] == WINDOWS_DPAPI_BACKEND
    assert "private-text-value" not in raw
    assert "private-tts-value" not in raw
    assert store.status(FIELDS) == {
        "text_api_key": True,
        "tts_api_key": True,
    }
    assert store.get("text_api_key") == "private-text-value"
    assert store.metadata()["protected"] is True

    store.update({"text_api_key": None, "tts_api_key": "rotated-tts"})

    assert store.get("text_api_key") is None
    assert store.get("tts_api_key") == "rotated-tts"
    assert "rotated-tts" not in path.read_text(encoding="utf-8")


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI migration contract")
def test_plaintext_secret_file_migrates_without_plaintext_backup(
    tmp_path: Path,
) -> None:
    path = tmp_path / "secrets.json"
    legacy_secret = "legacy-private-value"
    path.write_text(
        json.dumps({"text_api_key": legacy_secret}),
        encoding="utf-8",
    )

    store = PlatformSecretStore(path, allowed_fields=FIELDS)
    assert store.get("text_api_key") == legacy_secret

    raw = path.read_text(encoding="utf-8")
    document = json.loads(raw)
    assert legacy_secret not in raw
    assert document["backend"] == WINDOWS_DPAPI_BACKEND
    assert document["migration"] == {
        "source": "plaintext_json",
        "migrated_at": document["migration"]["migrated_at"],
        "fields": ["text_api_key"],
        "plaintext_backup_created": False,
    }
    assert list(tmp_path.glob("*")) == [path]


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI user binding")
def test_unreadable_dpapi_ciphertext_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "secrets.json"
    store = PlatformSecretStore(path, allowed_fields=FIELDS)
    store.update({"text_api_key": "private-value"})
    document = json.loads(path.read_text(encoding="utf-8"))
    document["entries"]["text_api_key"]["ciphertext"] = "aW52YWxpZA=="
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValidationError, match="current user"):
        store.get("text_api_key")


def test_portable_fallback_requires_consent_and_reports_warning(
    tmp_path: Path,
) -> None:
    path = tmp_path / "portable.json"
    store = PlatformSecretStore(
        path,
        allowed_fields=FIELDS,
        platform_name="posix",
    )

    with pytest.raises(ValidationError, match="explicit portable"):
        store.update({"text_api_key": "portable-value"})

    store.update(
        {"text_api_key": "portable-value"},
        portable_fallback_consent=True,
    )

    assert store.get("text_api_key") == "portable-value"
    assert store.metadata() == {
        "schema_version": 1,
        "backend": PORTABLE_PLAINTEXT_BACKEND,
        "protected": False,
        "portable_fallback_warning": True,
        "migration_required": False,
        "migration": None,
    }


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI settings contract")
def test_operator_settings_exposes_metadata_only_and_supports_delete(
    tmp_path: Path,
) -> None:
    settings = OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "settings.json",
        secrets_path=tmp_path / "secrets.json",
    )
    saved = settings.update_settings(
        {"secrets": {"text_api_key": "operator-private"}}
    )

    assert saved["secret_store"]["backend"] == WINDOWS_DPAPI_BACKEND
    assert saved["secret_store"]["protected"] is True
    assert "operator-private" not in json.dumps(saved)
    assert "operator-private" not in settings.secrets_path.read_text(
        encoding="utf-8"
    )

    deleted = settings.update_settings(
        {"secrets": {"text_api_key": None}}
    )
    assert deleted["secret_status"]["text_api_key"] is False
    assert settings.reveal_secret("text_api_key") is None
