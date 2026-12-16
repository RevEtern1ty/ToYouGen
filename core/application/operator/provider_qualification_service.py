"""Check whether configured providers can satisfy production requirements."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from core.application.operator.settings_service import OperatorSettingsService
from core.infrastructure.storage.atomic import atomic_write_json
from exceptions.validation import ValidationError


QUALIFICATION_SCHEMA_VERSION = 1
LIVE_CANARY_AUTHORIZATION = "AUTHORIZE LIVE PROVIDER TEST"
QUALIFICATION_TTL_DAYS = 30
PROVIDER_FAULT_CASES = frozenset(
    {
        "http_401",
        "http_403",
        "http_404",
        "http_429",
        "http_5xx",
        "timeout",
        "truncated_response",
        "invalid_schema",
        "wrong_content_type",
        "cancelled",
    }
)


class ProviderQualificationService:
    """Persist honest provider qualification without implicit live calls."""

    def __init__(
        self,
        settings: OperatorSettingsService | None = None,
        *,
        store_path: Path | None = None,
        now: Callable[[], datetime] | None = None,
        live_runner: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None,
    ) -> None:
        self.settings = settings or OperatorSettingsService()
        state_directory = self.settings.base_dir / (
            "runtime" if self.settings.managed_runtime else "output/.toyougen"
        )
        self.store_path = Path(store_path) if store_path else (
            state_directory / "provider_qualification.json"
        )
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._live_runner = live_runner

    def snapshot(self) -> dict[str, Any]:
        settings = self.settings.get_settings()
        document = self._read_document()
        providers = [
            self._provider_status("text", settings, document),
            self._provider_status("tts", settings, document),
        ]
        return {
            "schema_version": QUALIFICATION_SCHEMA_VERSION,
            "live_calls_automatic": False,
            "live_authorization_phrase": LIVE_CANARY_AUTHORIZATION,
            "providers": providers,
            "adapter_contracts": document["adapter_contracts"],
        }

    def record_fake_fault_contract(
        self,
        provider: str,
        outcomes: Mapping[str, bool],
    ) -> dict[str, Any]:
        if not isinstance(provider, str) or not provider.strip():
            raise ValidationError("provider must be a non-empty string")
        if set(outcomes) != PROVIDER_FAULT_CASES:
            missing = sorted(PROVIDER_FAULT_CASES - set(outcomes))
            extra = sorted(set(outcomes) - PROVIDER_FAULT_CASES)
            raise ValidationError(
                "provider fault matrix mismatch; missing="
                + ",".join(missing)
                + "; extra="
                + ",".join(extra)
            )
        if not all(value is True for value in outcomes.values()):
            failed = sorted(key for key, value in outcomes.items() if value is not True)
            raise ValidationError(
                "provider fault contract failed: " + ", ".join(failed)
            )
        document = self._read_document()
        document["adapter_contracts"][provider.strip()] = {
            "status": "VERIFIED",
            "mode": "DETERMINISTIC_FAKE_TRANSPORT",
            "verified_at": _iso(self._now()),
            "cases": sorted(PROVIDER_FAULT_CASES),
            "live_call_performed": False,
        }
        self._write_document(document)
        return dict(document["adapter_contracts"][provider.strip()])

    def run_live_canary(
        self,
        kind: str,
        *,
        authorization: str,
        max_cost_usd: float,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        if authorization != LIVE_CANARY_AUTHORIZATION:
            raise ValidationError("live provider authorization phrase is invalid")
        if (
            isinstance(max_cost_usd, bool)
            or not isinstance(max_cost_usd, (int, float))
            or not 0 < float(max_cost_usd) <= 10
        ):
            raise ValidationError("max_cost_usd must be greater than 0 and at most 10")
        if self._live_runner is None:
            raise ValidationError(
                "live provider qualification runner is not configured"
            )
        snapshot = self.snapshot()
        provider = next(
            (item for item in snapshot["providers"] if item["kind"] == kind),
            None,
        )
        if provider is None:
            raise ValidationError("provider kind must be text or tts")
        if not provider["configured"]:
            raise ValidationError(f"{kind} provider is not configured")
        if cancel_requested is not None and cancel_requested():
            now = self._now()
            record = {
                "state": "CANCELLED",
                "provider": provider["provider"],
                "config_fingerprint": provider["config_fingerprint"],
                "tested_at": _iso(now),
                "expires_at": _iso(now),
                "mode": "LIVE_CANARY",
                "max_cost_usd": float(max_cost_usd),
                "actual_cost_usd": 0.0,
                "request_id": None,
                "failure_code": "cancelled_before_request",
                "live_call_performed": False,
            }
            document = self._read_document()
            document["records"][kind] = record
            self._write_document(document)
            return record
        request = {
            "kind": kind,
            "provider": provider["provider"],
            "config_fingerprint": provider["config_fingerprint"],
            "max_cost_usd": float(max_cost_usd),
        }
        raw_result = self._live_runner(request)
        result = _validated_live_result(raw_result, float(max_cost_usd))
        now = self._now()
        record = {
            "state": "QUALIFIED" if result["success"] else "FAILED",
            "provider": provider["provider"],
            "config_fingerprint": provider["config_fingerprint"],
            "tested_at": _iso(now),
            "expires_at": _iso(now + timedelta(days=QUALIFICATION_TTL_DAYS)),
            "mode": "LIVE_CANARY",
            "max_cost_usd": float(max_cost_usd),
            "actual_cost_usd": result["actual_cost_usd"],
            "request_id": result.get("request_id"),
            "failure_code": result.get("failure_code"),
            "live_call_performed": True,
        }
        document = self._read_document()
        document["records"][kind] = record
        self._write_document(document)
        return record

    def _provider_status(
        self,
        kind: str,
        settings: Mapping[str, Any],
        document: Mapping[str, Any],
    ) -> dict[str, Any]:
        values = settings["settings"]
        secret_status = settings["secret_status"]
        if kind == "text":
            provider = values["text_provider"]
            configured = (
                provider == "mock"
                or (
                    provider == "local_http"
                    and settings.get("provider_privacy", {}).get("scope")
                    != "BLOCKED_LEGACY_REMOTE"
                    and bool(values["text_endpoint"] and values["text_model"])
                )
                or (
                    provider == "remote_http"
                    and bool(
                        values["text_endpoint"]
                        and values["text_model"]
                        and values["text_remote_consent_host"]
                    )
                )
                or (
                    provider == "openai"
                    and secret_status["text_api_key"]
                    and bool(values["text_remote_consent_host"])
                )
            )
            config = {
                "provider": provider,
                "model": values["text_model"],
                "endpoint": values["text_endpoint"],
                "consent_host": values["text_remote_consent_host"],
            }
        else:
            provider = values["tts_provider"]
            configured = (
                provider in {"mock", "manual"}
                or (provider == "elevenlabs" and secret_status["tts_api_key"])
            )
            config = {
                "provider": provider,
                "model": values["tts_model"],
                "endpoint": values["tts_endpoint"],
                "voice": values["tts_voice"],
            }
        fingerprint = _fingerprint(config)
        state = "NOT_CONFIGURED" if not configured else "NOT_TESTED"
        evidence: dict[str, Any] | None = None
        if provider == "mock":
            state = "QUALIFIED"
            evidence = {
                "mode": "DETERMINISTIC_OFFLINE",
                "live_call_performed": False,
            }
        elif provider == "manual":
            state = "NOT_APPLICABLE"
        record = document["records"].get(kind)
        if configured and isinstance(record, dict):
            if record.get("config_fingerprint") != fingerprint:
                state = "STALE"
            elif _expired(record.get("expires_at"), self._now()):
                state = "EXPIRED"
            elif record.get("state") in {"QUALIFIED", "FAILED", "CANCELLED"}:
                state = str(record["state"])
            evidence = _public_record(record)
        return {
            "kind": kind,
            "provider": provider,
            "configured": bool(configured),
            "state": state,
            "config_fingerprint": fingerprint,
            "evidence": evidence,
        }

    def _read_document(self) -> dict[str, Any]:
        if not self.store_path.is_file():
            return {
                "schema_version": QUALIFICATION_SCHEMA_VERSION,
                "records": {},
                "adapter_contracts": {},
            }
        try:
            value = json.loads(self.store_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(
                f"invalid provider qualification store: {exc}"
            ) from exc
        if not isinstance(value, dict):
            raise ValidationError("provider qualification store must be an object")
        if value.get("schema_version") != QUALIFICATION_SCHEMA_VERSION:
            raise ValidationError("provider qualification schema is unsupported")
        records = value.get("records")
        contracts = value.get("adapter_contracts")
        if not isinstance(records, dict) or not isinstance(contracts, dict):
            raise ValidationError("provider qualification store is malformed")
        return {
            "schema_version": QUALIFICATION_SCHEMA_VERSION,
            "records": dict(records),
            "adapter_contracts": dict(contracts),
        }

    def _write_document(self, document: Mapping[str, Any]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.store_path, dict(document))


def _validated_live_result(
    value: Mapping[str, Any],
    max_cost_usd: float,
) -> dict[str, Any]:
    if not isinstance(value, Mapping) or not isinstance(value.get("success"), bool):
        raise ValidationError("live provider result is invalid")
    actual = value.get("actual_cost_usd", 0.0)
    if isinstance(actual, bool) or not isinstance(actual, (int, float)) or actual < 0:
        raise ValidationError("live provider actual cost is invalid")
    if float(actual) > max_cost_usd:
        raise ValidationError("live provider result exceeded the authorized cost cap")
    result = {
        "success": bool(value["success"]),
        "actual_cost_usd": float(actual),
    }
    for field in ("request_id", "failure_code"):
        raw = value.get(field)
        if raw is not None:
            if not isinstance(raw, str) or not raw.strip():
                raise ValidationError(f"live provider {field} is invalid")
            result[field] = raw.strip()[:256]
    return result


def _fingerprint(value: Mapping[str, Any]) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _expired(value: Any, now: datetime) -> bool:
    if not isinstance(value, str):
        return True
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return True
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed <= now


def _public_record(record: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {
        "state",
        "provider",
        "tested_at",
        "expires_at",
        "mode",
        "max_cost_usd",
        "actual_cost_usd",
        "request_id",
        "failure_code",
        "live_call_performed",
    }
    return {key: record.get(key) for key in sorted(allowed) if key in record}


def _iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()
