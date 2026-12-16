"""Validate operator preferences and resolve managed runtime directories."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from core.domain.config.url_validation import (
    endpoint_hostname,
    is_loopback_hostname,
    require_loopback_endpoint,
    require_remote_consent,
    require_remote_https_endpoint,
)
from core.domain.pricing import default_pricing_catalog
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.security import PlatformSecretStore
from core.infrastructure.storage.paths import (
    CONFIG_DIR,
    MANAGED_RUNTIME,
    RUNTIME_ROOT,
    SECRETS_DIR,
    ensure_within_root,
)
from exceptions.validation import ValidationError


SETTINGS_DIR_NAME = ".toyougen"
SECRET_FIELDS = frozenset({"text_api_key", "tts_api_key"})
ALLOWED_PROVIDERS = frozenset(
    {"mock", "local_http", "remote_http", "openai"}
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "data_dir": "data",
    "output_dir": "output",
    "export_dir": "exports",
    "backup_dir": "backups",
    "text_provider": "mock",
    "text_model": "llama3.1:8b",
    "text_endpoint": "http://localhost:11434/api/generate",
    "text_remote_consent_host": "",
    "text_timeout_sec": 30,
    "retry_count": 3,
    "default_language": "Russian",
    "default_channel_style": "documentary",
    "default_target_duration_sec": 480,
    "ffmpeg_path": "ffmpeg",
    "ffprobe_path": "ffprobe",
    "tts_provider": "not_configured",
    "tts_model": "eleven_multilingual_v2",
    "tts_voice": "default",
    "tts_endpoint": "",
    "tts_timeout_sec": 60,
    "max_asset_size_mb": 500,
    "application_port": 8765,
}


class OperatorSettingsService:
    def __init__(
        self,
        *,
        base_dir: Path | None = None,
        settings_path: Path | None = None,
        secrets_path: Path | None = None,
    ) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else RUNTIME_ROOT
        managed_defaults = base_dir is None and MANAGED_RUNTIME
        self.managed_runtime = managed_defaults
        runtime = self.base_dir / "data" / SETTINGS_DIR_NAME
        self.settings_path = (
            Path(settings_path)
            if settings_path is not None
            else (
                CONFIG_DIR / "settings.json"
                if managed_defaults
                else runtime / "settings.json"
            )
        )
        self.secrets_path = (
            Path(secrets_path)
            if secrets_path is not None
            else (
                SECRETS_DIR / "secrets.json"
                if managed_defaults
                else runtime / "secrets.json"
            )
        )
        self.default_settings = deepcopy(DEFAULT_SETTINGS)
        self.secret_store = PlatformSecretStore(
            self.secrets_path,
            allowed_fields=SECRET_FIELDS,
        )
        if managed_defaults:
            self.default_settings.update(
                {"data_dir": "projects", "output_dir": "outputs"}
            )

    def get_settings(self) -> dict[str, Any]:
        initialized = self.settings_path.is_file()
        stored = self._read_json(self.settings_path, "operator settings")
        unknown = sorted(set(stored) - set(self.default_settings))
        if unknown:
            raise ValidationError(
                "operator settings contain unknown fields: "
                + ", ".join(unknown)
            )
        merged = deepcopy(self.default_settings)
        merged.update(stored)
        validated = self._validate(merged, allow_legacy_remote=True)
        resolved_paths = {
            field: str(self.resolve_runtime_path(validated[field], field))
            for field in (
                "data_dir",
                "output_dir",
                "export_dir",
                "backup_dir",
            )
        }
        resolved_paths["logs_dir"] = str(self.log_root)
        return {
            "initialized": initialized,
            "settings": validated,
            "resolved_paths": resolved_paths,
            "secret_status": self.secret_store.status(SECRET_FIELDS),
            "secret_store": self.secret_store.metadata(),
            "provider_privacy": _provider_privacy(validated),
            "pricing": _pricing_summary(validated),
        }

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("settings payload must be an object")
        allowed = (set(self.default_settings) - {"text_remote_consent_host"}) | {
            "secrets",
            "portable_secret_store_consent",
            "text_remote_consent",
        }
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise ValidationError(
                "settings update contains unknown fields: "
                + ", ".join(unknown)
            )
        secrets_update = payload.get("secrets")
        if secrets_update is not None:
            self._validate_secrets_update(secrets_update)

        portable_consent = payload.get("portable_secret_store_consent", False)
        if not isinstance(portable_consent, bool):
            raise ValidationError(
                "portable_secret_store_consent must be a boolean"
            )

        remote_consent = payload.get("text_remote_consent")
        if remote_consent is not None and not isinstance(remote_consent, bool):
            raise ValidationError("text_remote_consent must be a boolean")

        current = self.get_settings()["settings"]
        candidate = dict(current)
        candidate.update(
            {
                key: value
                for key, value in payload.items()
                if key not in {
                    "secrets",
                    "portable_secret_store_consent",
                    "text_remote_consent",
                }
            }
        )
        provider = candidate.get("text_provider")
        endpoint = candidate.get("text_endpoint")
        if provider in {"remote_http", "openai"}:
            if remote_consent is True:
                candidate["text_remote_consent_host"] = endpoint_hostname(
                    _required_text(endpoint, "text_endpoint"),
                    "text_endpoint",
                )
            elif remote_consent is False:
                candidate["text_remote_consent_host"] = ""
        else:
            candidate["text_remote_consent_host"] = ""
        validated = self._validate(candidate)
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            self.settings_path,
            json.dumps(validated, indent=2, sort_keys=True) + "\n",
        )

        if secrets_update is not None:
            self._update_secrets(
                secrets_update,
                portable_fallback_consent=portable_consent,
            )
        return self.get_settings()

    def resolve_runtime_path(self, value: Any, field: str) -> Path:
        text = _required_text(value, field)
        candidate = Path(text)
        if not candidate.is_absolute():
            candidate = self.base_dir / candidate
        try:
            return ensure_within_root(candidate, self.base_dir)
        except ValidationError as exc:
            raise ValidationError(
                f"{field} must stay inside the repository root or managed "
                "application data root"
            ) from exc

    def reveal_secret(self, field: str) -> str | None:
        if field not in SECRET_FIELDS:
            raise ValidationError("unknown secret field")
        return self.secret_store.get(field)

    @property
    def log_root(self) -> Path:
        suffix = "logs" if self.managed_runtime else "output/.toyougen/logs"
        return ensure_within_root(self.base_dir / suffix, self.base_dir)

    def known_folders(self) -> dict[str, Path]:
        snapshot = self.get_settings()
        paths = snapshot["resolved_paths"]
        return {
            "projects": Path(paths["data_dir"]),
            "outputs": Path(paths["output_dir"]),
            "exports": Path(paths["export_dir"]),
            "backups": Path(paths["backup_dir"]),
            "logs": Path(paths["logs_dir"]),
        }

    def open_known_folder(
        self,
        folder: str,
        *,
        opener: Any | None = None,
    ) -> dict[str, str]:
        known = self.known_folders()
        if folder not in known:
            raise ValidationError("unknown managed folder")
        path = ensure_within_root(known[folder], self.base_dir)
        path.mkdir(parents=True, exist_ok=True)
        selected_opener = opener or getattr(os, "startfile", None)
        if selected_opener is None:
            raise ValidationError("opening folders is supported on Windows only")
        selected_opener(str(path))
        return {"status": "OPENED", "folder": folder, "path": str(path)}

    @property
    def topics_file(self) -> Path:
        if not self.managed_runtime:
            return self.base_dir / "topics.yaml"
        values = self.get_settings()["settings"]
        return self.resolve_runtime_path(
            values["data_dir"], "data_dir"
        ) / "topics.yaml"

    def _validate(
        self,
        values: dict[str, Any],
        *,
        allow_legacy_remote: bool = False,
    ) -> dict[str, Any]:
        result = dict(values)
        for field in (
            "data_dir",
            "output_dir",
            "export_dir",
            "backup_dir",
        ):
            result[field] = _required_text(result.get(field), field)
            self.resolve_runtime_path(result[field], field)

        provider = _required_text(result.get("text_provider"), "text_provider")
        if provider not in ALLOWED_PROVIDERS:
            raise ValidationError(
                "text_provider must be one of: "
                + ", ".join(sorted(ALLOWED_PROVIDERS))
            )
        result["text_provider"] = provider
        result["text_model"] = _required_text(
            result.get("text_model"), "text_model"
        )
        result["text_endpoint"] = _endpoint(
            result.get("text_endpoint"), "text_endpoint"
        )
        if provider == "local_http":
            try:
                result["text_endpoint"] = require_loopback_endpoint(
                    result["text_endpoint"],
                    "text_endpoint",
                )
            except ValueError as exc:
                legacy_remote = not is_loopback_hostname(
                    endpoint_hostname(result["text_endpoint"], "text_endpoint")
                )
                if not (allow_legacy_remote and legacy_remote):
                    raise ValidationError(str(exc)) from exc
        if provider in {"remote_http", "openai"}:
            try:
                result["text_endpoint"] = require_remote_https_endpoint(
                    result["text_endpoint"],
                    "text_endpoint",
                )
                result["text_remote_consent_host"] = require_remote_consent(
                    result["text_endpoint"],
                    result.get("text_remote_consent_host"),
                    "text_endpoint",
                )
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
        else:
            result["text_remote_consent_host"] = ""
        if (
            provider == "openai"
            and result["text_endpoint"]
            != "https://api.openai.com/v1/responses"
        ):
            raise ValidationError(
                "OpenAI text_endpoint must be "
                "https://api.openai.com/v1/responses"
            )
        result["text_timeout_sec"] = _integer(
            result.get("text_timeout_sec"),
            "text_timeout_sec",
            1,
            3600,
        )
        result["retry_count"] = _integer(
            result.get("retry_count"), "retry_count", 0, 10
        )
        result["default_language"] = _required_text(
            result.get("default_language"), "default_language"
        )
        result["default_channel_style"] = _required_text(
            result.get("default_channel_style"), "default_channel_style"
        )
        result["default_target_duration_sec"] = _integer(
            result.get("default_target_duration_sec"),
            "default_target_duration_sec",
            60,
            6 * 60 * 60,
        )
        result["ffmpeg_path"] = _required_text(
            result.get("ffmpeg_path"), "ffmpeg_path"
        )
        result["ffprobe_path"] = _required_text(
            result.get("ffprobe_path"), "ffprobe_path"
        )
        result["tts_provider"] = _required_text(
            result.get("tts_provider"), "tts_provider"
        )
        if result["tts_provider"] not in {
            "not_configured",
            "mock",
            "manual",
            "elevenlabs",
        }:
            raise ValidationError(
                "tts_provider must be not_configured, mock, manual, or elevenlabs"
            )
        result["tts_model"] = _required_text(
            result.get("tts_model"), "tts_model"
        )
        result["tts_voice"] = _required_text(
            result.get("tts_voice"), "tts_voice"
        )
        tts_endpoint = result.get("tts_endpoint")
        result["tts_endpoint"] = (
            _endpoint(tts_endpoint, "tts_endpoint")
            if str(tts_endpoint or "").strip()
            else ""
        )
        if (
            result["tts_provider"] == "elevenlabs"
            and result["tts_endpoint"] != "https://api.elevenlabs.io/v1"
        ):
            raise ValidationError(
                "ElevenLabs tts_endpoint must be "
                "https://api.elevenlabs.io/v1"
            )
        result["tts_timeout_sec"] = _integer(
            result.get("tts_timeout_sec"),
            "tts_timeout_sec",
            1,
            3600,
        )
        result["max_asset_size_mb"] = _integer(
            result.get("max_asset_size_mb"),
            "max_asset_size_mb",
            1,
            2048,
        )
        result["application_port"] = _integer(
            result.get("application_port"),
            "application_port",
            1024,
            65535,
        )
        return result

    def _update_secrets(
        self,
        payload: Any,
        *,
        portable_fallback_consent: bool,
    ) -> None:
        self._validate_secrets_update(payload)
        self.secret_store.update(
            payload,
            portable_fallback_consent=portable_fallback_consent,
        )

    @staticmethod
    def _validate_secrets_update(payload: Any) -> None:
        if not isinstance(payload, dict):
            raise ValidationError("secrets must be an object")
        unknown = sorted(set(payload) - SECRET_FIELDS)
        if unknown:
            raise ValidationError(
                "secrets contain unknown fields: " + ", ".join(unknown)
            )
        for field, value in payload.items():
            if value is not None and not isinstance(value, str):
                raise ValidationError(f"{field} must be a string or null")

    @staticmethod
    def _read_json(path: Path, label: str) -> dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid {label}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError(f"invalid {label}: root must be an object")
        return dict(value)


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer")
    if not minimum <= value <= maximum:
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return value


def _endpoint(value: Any, field: str) -> str:
    text = _required_text(value, field)
    try:
        parsed = urlsplit(text)
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValidationError(f"{field} must be a valid HTTP(S) URL") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValidationError(f"{field} must be a valid HTTP(S) URL")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValidationError(f"{field} must not contain credentials or fragments")
    if parsed_port is not None and not 1 <= parsed_port <= 65535:
        raise ValidationError(f"{field} contains an invalid port")
    return text


def _provider_privacy(values: dict[str, Any]) -> dict[str, Any]:
    provider = values["text_provider"]
    endpoint = values["text_endpoint"]
    hostname = endpoint_hostname(endpoint, "text_endpoint")
    remote = provider in {"remote_http", "openai"}
    legacy_remote = provider == "local_http" and not is_loopback_hostname(
        hostname
    )
    return {
        "scope": (
            "OFFLINE"
            if provider == "mock"
            else "BLOCKED_LEGACY_REMOTE"
            if legacy_remote
            else "REMOTE_HTTP"
            if remote
            else "LOCAL_HTTP"
        ),
        "hostname": hostname,
        "remote_consent_required": remote or legacy_remote,
        "remote_consent_recorded": (
            remote and values.get("text_remote_consent_host") == hostname
        ),
        "proxies_allowed": False,
        "redirect_host_changes_allowed": False,
        "migration_required": legacy_remote,
    }


def _pricing_summary(values: dict[str, Any]) -> dict[str, Any]:
    catalog = default_pricing_catalog()
    text_provider = values["text_provider"]
    tts_provider = values["tts_provider"]
    text = None
    if text_provider in {"openai", "remote_http"}:
        text = catalog.estimate(
            text_provider,
            values["text_model"],
            {
                "input_tokens": 0,
                "cached_input_tokens": 0,
                "output_tokens": 0,
            },
        ).to_dict()
    tts = None
    if tts_provider == "elevenlabs":
        tts = catalog.estimate(
            "elevenlabs",
            values["tts_model"],
            {"characters": 0},
        ).to_dict()
    return {
        "catalog_version": catalog.catalog_version,
        "text": text,
        "tts": tts,
    }
