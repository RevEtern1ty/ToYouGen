"""Protect operator secrets using the current operating system account."""

from __future__ import annotations

import base64
import ctypes
import json
import os
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from core.infrastructure.storage.atomic import atomic_write_text
from exceptions.validation import ValidationError


SECRET_STORE_SCHEMA_VERSION = 1
WINDOWS_DPAPI_BACKEND = "windows_dpapi_current_user"
PORTABLE_PLAINTEXT_BACKEND = "portable_plaintext_consent_required"
_DPAPI_ENTROPY = b"ToYouGen/secret-store/v1"
_DPAPI_UI_FORBIDDEN = 0x1


class PlatformSecretStore:
    """Versioned provider-secret store with Windows current-user protection."""

    def __init__(
        self,
        path: Path,
        *,
        allowed_fields: set[str] | frozenset[str],
        platform_name: str | None = None,
    ):
        self.path = Path(path)
        self.allowed_fields = frozenset(allowed_fields)
        self.platform_name = platform_name or os.name

    def get(self, field: str) -> str | None:
        self._require_field(field)
        document = self._load_document(migrate_windows_legacy=True)
        entry = _entry(document, field)
        if entry is None:
            return None
        backend = document["backend"]
        if backend == WINDOWS_DPAPI_BACKEND:
            return _dpapi_unprotect(_required_ciphertext(entry, field))
        if backend == PORTABLE_PLAINTEXT_BACKEND:
            return _required_plaintext(entry, field)
        raise ValidationError("secret store backend is unsupported")

    def status(self, fields: set[str] | frozenset[str]) -> dict[str, bool]:
        requested = frozenset(fields)
        unknown = sorted(requested - self.allowed_fields)
        if unknown:
            raise ValidationError(
                "unknown secret fields: " + ", ".join(unknown)
            )
        document = self._load_document(migrate_windows_legacy=True)
        entries = document.get("entries", {})
        return {field: field in entries for field in sorted(requested)}

    def update(
        self,
        values: Mapping[str, str | None],
        *,
        portable_fallback_consent: bool = False,
    ) -> None:
        unknown = sorted(set(values) - self.allowed_fields)
        if unknown:
            raise ValidationError(
                "unknown secret fields: " + ", ".join(unknown)
            )
        normalized: dict[str, str | None] = {}
        for field, value in values.items():
            if value is not None and not isinstance(value, str):
                raise ValidationError(f"{field} must be a string or null")
            normalized[field] = value.strip() if isinstance(value, str) else None

        if not self.path.is_file() and not any(normalized.values()):
            return

        existing = self._load_document(migrate_windows_legacy=True)
        backend = _selected_backend(
            existing.get("backend"),
            platform_name=self.platform_name,
            existing_portable_store=(
                self.path.is_file()
                and existing.get("legacy_plaintext") is not True
            ),
            portable_fallback_consent=portable_fallback_consent,
        )
        entries = dict(existing.get("entries", {}))
        changed = False
        now = _utc_now()
        for field, value in normalized.items():
            if value is None:
                changed = entries.pop(field, None) is not None or changed
                continue
            if not value:
                continue
            entries[field] = _protected_entry(backend, value, now)
            changed = True
        if not changed and self.path.is_file():
            return
        migration = existing.get("migration")
        if existing.get("legacy_plaintext") is True:
            migration = {
                "source": "plaintext_json",
                "migrated_at": now,
                "fields": sorted(existing.get("entries", {})),
                "plaintext_backup_created": False,
            }
        self._write_document(backend, entries, migration=migration)

    def metadata(self) -> dict[str, Any]:
        document = self._load_document(migrate_windows_legacy=True)
        backend = document["backend"]
        return {
            "schema_version": SECRET_STORE_SCHEMA_VERSION,
            "backend": backend,
            "protected": backend == WINDOWS_DPAPI_BACKEND,
            "portable_fallback_warning": (
                backend == PORTABLE_PLAINTEXT_BACKEND
            ),
            "migration_required": document.get("legacy_plaintext") is True,
            "migration": document.get("migration"),
        }

    def _load_document(self, *, migrate_windows_legacy: bool) -> dict[str, Any]:
        if not self.path.is_file():
            return {
                "schema_version": SECRET_STORE_SCHEMA_VERSION,
                "backend": _default_backend(self.platform_name),
                "entries": {},
            }
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid operator secret store: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("invalid operator secret store: expected object")
        if value.get("schema_version") == SECRET_STORE_SCHEMA_VERSION:
            document = _validate_document(value, self.allowed_fields)
            if (
                self.platform_name == "nt"
                and document["backend"] == PORTABLE_PLAINTEXT_BACKEND
            ):
                document = self._migrate_portable_to_dpapi(document)
            return document

        legacy = {
            field: raw
            for field, raw in value.items()
            if field in self.allowed_fields
            and isinstance(raw, str)
            and raw.strip()
        }
        unknown = sorted(set(value) - self.allowed_fields)
        if unknown:
            raise ValidationError(
                "operator secrets contain unknown fields: " + ", ".join(unknown)
            )
        document = {
            "schema_version": SECRET_STORE_SCHEMA_VERSION,
            "backend": (
                WINDOWS_DPAPI_BACKEND
                if self.platform_name == "nt"
                else PORTABLE_PLAINTEXT_BACKEND
            ),
            "entries": {
                field: {"plaintext": raw.strip(), "updated_at": None}
                for field, raw in legacy.items()
            },
            "legacy_plaintext": True,
        }
        if self.platform_name == "nt" and migrate_windows_legacy:
            return self._migrate_legacy_to_dpapi(document)
        return document

    def _migrate_legacy_to_dpapi(self, document: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        entries = {
            field: _protected_entry(
                WINDOWS_DPAPI_BACKEND,
                _required_plaintext(entry, field),
                now,
            )
            for field, entry in document["entries"].items()
        }
        migration = {
            "source": "plaintext_json",
            "migrated_at": now,
            "fields": sorted(entries),
            "plaintext_backup_created": False,
        }
        self._write_document(
            WINDOWS_DPAPI_BACKEND,
            entries,
            migration=migration,
        )
        return self._load_document(migrate_windows_legacy=False)

    def _migrate_portable_to_dpapi(self, document: dict[str, Any]) -> dict[str, Any]:
        now = _utc_now()
        entries = {
            field: _protected_entry(
                WINDOWS_DPAPI_BACKEND,
                _required_plaintext(entry, field),
                now,
            )
            for field, entry in document["entries"].items()
        }
        migration = {
            "source": PORTABLE_PLAINTEXT_BACKEND,
            "migrated_at": now,
            "fields": sorted(entries),
            "plaintext_backup_created": False,
        }
        self._write_document(
            WINDOWS_DPAPI_BACKEND,
            entries,
            migration=migration,
        )
        return self._load_document(migrate_windows_legacy=False)

    def _write_document(
        self,
        backend: str,
        entries: Mapping[str, Any],
        *,
        migration: Any = None,
    ) -> None:
        document: dict[str, Any] = {
            "schema_version": SECRET_STORE_SCHEMA_VERSION,
            "backend": backend,
            "entries": dict(entries),
        }
        if migration is not None:
            document["migration"] = migration
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            self.path,
            json.dumps(document, indent=2, sort_keys=True) + "\n",
        )
        if self.platform_name != "nt":
            try:
                self.path.chmod(0o600)
            except OSError as exc:
                raise ValidationError(
                    f"cannot restrict portable secret-store permissions: {exc}"
                ) from exc

    def _require_field(self, field: str) -> None:
        if field not in self.allowed_fields:
            raise ValidationError("unknown secret field")


def _validate_document(
    value: Mapping[str, Any],
    allowed_fields: frozenset[str],
) -> dict[str, Any]:
    allowed_document_fields = {
        "schema_version",
        "backend",
        "entries",
        "migration",
    }
    unknown = sorted(set(value) - allowed_document_fields)
    if unknown:
        raise ValidationError(
            "secret store contains unknown fields: " + ", ".join(unknown)
        )
    backend = value.get("backend")
    if backend not in {WINDOWS_DPAPI_BACKEND, PORTABLE_PLAINTEXT_BACKEND}:
        raise ValidationError("secret store backend is unsupported")
    entries = value.get("entries")
    if not isinstance(entries, dict):
        raise ValidationError("secret store entries must be an object")
    unknown_entries = sorted(set(entries) - allowed_fields)
    if unknown_entries:
        raise ValidationError(
            "secret store contains unknown entries: " + ", ".join(unknown_entries)
        )
    for field, entry in entries.items():
        if not isinstance(entry, dict):
            raise ValidationError(f"secret store entry is invalid: {field}")
        if backend == WINDOWS_DPAPI_BACKEND:
            _required_ciphertext(entry, field)
        else:
            _required_plaintext(entry, field)
    return dict(value)


def _selected_backend(
    existing_backend: Any,
    *,
    platform_name: str,
    existing_portable_store: bool,
    portable_fallback_consent: bool,
) -> str:
    if platform_name == "nt":
        return WINDOWS_DPAPI_BACKEND
    if (
        existing_backend == PORTABLE_PLAINTEXT_BACKEND
        and existing_portable_store
    ):
        return existing_backend
    if not portable_fallback_consent:
        raise ValidationError(
            "portable secret storage is unprotected; explicit portable "
            "fallback consent is required"
        )
    return PORTABLE_PLAINTEXT_BACKEND


def _default_backend(platform_name: str = os.name) -> str:
    return (
        WINDOWS_DPAPI_BACKEND
        if platform_name == "nt"
        else PORTABLE_PLAINTEXT_BACKEND
    )


def _entry(document: Mapping[str, Any], field: str) -> dict[str, Any] | None:
    entries = document.get("entries")
    if not isinstance(entries, dict):
        raise ValidationError("secret store entries must be an object")
    value = entries.get(field)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValidationError(f"secret store entry is invalid: {field}")
    return value


def _protected_entry(backend: str, value: str, updated_at: str) -> dict[str, Any]:
    if backend == WINDOWS_DPAPI_BACKEND:
        return {
            "ciphertext": base64.b64encode(
                _dpapi_protect(value)
            ).decode("ascii"),
            "updated_at": updated_at,
        }
    return {"plaintext": value, "updated_at": updated_at}


def _required_ciphertext(entry: Mapping[str, Any], field: str) -> bytes:
    value = entry.get("ciphertext")
    if not isinstance(value, str) or not value:
        raise ValidationError(f"protected secret entry is invalid: {field}")
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValidationError(
            f"protected secret entry is invalid: {field}"
        ) from exc


def _required_plaintext(entry: Mapping[str, Any], field: str) -> str:
    value = entry.get("plaintext")
    if not isinstance(value, str) or not value:
        raise ValidationError(f"portable secret entry is invalid: {field}")
    return value


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _dpapi_protect(value: str) -> bytes:
    if os.name != "nt":
        raise ValidationError("Windows DPAPI is unavailable on this platform")
    return _crypt_protect(value.encode("utf-8"))


def _dpapi_unprotect(value: bytes) -> str:
    if os.name != "nt":
        raise ValidationError("Windows DPAPI is unavailable on this platform")
    try:
        return _crypt_unprotect(value).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError(
            "protected secret cannot be decoded for the current user"
        ) from exc


def _crypt_protect(data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    input_blob, input_buffer = _blob(data)
    entropy_blob, entropy_buffer = _blob(_DPAPI_ENTROPY)
    output_blob = _DataBlob()
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    success = crypt32.CryptProtectData(
        ctypes.byref(input_blob),
        "ToYouGen provider secret",
        ctypes.byref(entropy_blob),
        None,
        None,
        _DPAPI_UI_FORBIDDEN,
        ctypes.byref(output_blob),
    )
    del input_buffer, entropy_buffer
    if not success:
        raise ValidationError(
            "Windows DPAPI could not protect the provider secret: "
            + str(ctypes.WinError(ctypes.get_last_error()))
        )
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def _crypt_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    input_blob, input_buffer = _blob(data)
    entropy_blob, entropy_buffer = _blob(_DPAPI_ENTROPY)
    output_blob = _DataBlob()
    description = wintypes.LPWSTR()
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    success = crypt32.CryptUnprotectData(
        ctypes.byref(input_blob),
        ctypes.byref(description),
        ctypes.byref(entropy_blob),
        None,
        None,
        _DPAPI_UI_FORBIDDEN,
        ctypes.byref(output_blob),
    )
    del input_buffer, entropy_buffer
    if not success:
        raise ValidationError(
            "Windows DPAPI could not reveal the provider secret for the "
            "current user"
        )
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        if description:
            kernel32.LocalFree(description)
        kernel32.LocalFree(output_blob.pbData)


def _blob(value: bytes) -> tuple[_DataBlob, Any]:
    buffer = ctypes.create_string_buffer(value)
    blob = _DataBlob(
        len(value),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    return blob, buffer


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
