"""Read application logs for the operator interface."""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.application.operator.settings_service import OperatorSettingsService
from core.infrastructure.logging.logger import redact_sensitive_text
from core.version import release_metadata
from exceptions.validation import ValidationError


MAX_TAIL_BYTES = 256 * 1024
MAX_RECENT_FILES = 12
MAX_LINES_PER_FILE = 200


class OperatorLogService:
    def __init__(self, settings: OperatorSettingsService | None = None) -> None:
        self.settings = settings or OperatorSettingsService()

    def recent(self) -> dict[str, Any]:
        entries = []
        for label, path in self._log_files()[:MAX_RECENT_FILES]:
            lines, truncated = _tail_lines(path, MAX_LINES_PER_FILE)
            entries.append(
                {
                    "source": label,
                    "path": str(path),
                    "lines": lines,
                    "truncated": truncated,
                    "size_bytes": path.stat().st_size,
                    "modified_at": _modified_at(path),
                }
            )
        return {
            "log_root": str(self.log_root),
            "entries": entries,
            "redacted": True,
        }

    def export_support_bundle(
        self,
        *,
        include_diagnostics: bool = True,
        include_logs: bool = True,
        anonymize_paths: bool = True,
        diagnostics: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not include_diagnostics and not include_logs:
            raise ValidationError(
                "support bundle must include diagnostics, application logs, or both"
            )
        self.log_root.mkdir(parents=True, exist_ok=True)
        bundle_id = (
            "support-"
            + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + f"-{uuid4().hex[:8]}.zip"
        )
        path = self.log_root / bundle_id
        snapshot = self.recent() if include_logs else {"entries": []}
        exclusions = {
            "api_keys": True,
            "project_source_content": True,
            "generated_scripts": True,
            "provider_raw_responses": True,
            "audio_video_assets": True,
        }
        manifest = {
            **release_metadata(),
            "created_at": _utc_now(),
            "redacted": True,
            "contains_secrets": False,
            "source_count": len(snapshot["entries"]),
            "include_diagnostics": include_diagnostics,
            "include_logs": include_logs,
            "anonymize_paths": anonymize_paths,
            "excluded": exclusions,
        }
        with zipfile.ZipFile(
            path,
            "x",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            )
            if include_diagnostics:
                sanitized = _sanitize_payload(
                    diagnostics or {},
                    base_dir=self.settings.base_dir,
                    anonymize_paths=anonymize_paths,
                )
                archive.writestr(
                    "diagnostics.json",
                    json.dumps(sanitized, indent=2, sort_keys=True) + "\n",
                )
            for index, entry in enumerate(snapshot["entries"]):
                lines = [
                    _sanitize_text(
                        line,
                        base_dir=self.settings.base_dir,
                        anonymize_paths=anonymize_paths,
                    )
                    for line in entry["lines"]
                ]
                content = "\n".join(lines)
                if content:
                    content += "\n"
                safe_name = Path(entry["source"]).name.replace("..", "_")
                archive.writestr(f"logs/{index:02d}-{safe_name}", content)
        return {
            "bundle_id": bundle_id,
            "path": str(path),
            "size_bytes": path.stat().st_size,
            "redacted": True,
            "contains_secrets": False,
            "included": {
                "technical_diagnostics": include_diagnostics,
                "application_logs": include_logs,
            },
            "excluded": exclusions,
            "anonymize_paths": anonymize_paths,
        }

    @property
    def log_root(self) -> Path:
        suffix = "logs" if self.settings.managed_runtime else "output/.toyougen/logs"
        return self.settings.base_dir / suffix

    def _log_files(self) -> list[tuple[str, Path]]:
        candidates: list[tuple[str, Path]] = []
        if self.log_root.is_dir():
            for path in self.log_root.glob("*.log*"):
                if path.is_file():
                    candidates.append((f"application/{path.name}", path))
        values = self.settings.get_settings()["settings"]
        output_root = self.settings.resolve_runtime_path(
            values["output_dir"], "output_dir"
        )
        jobs_root = output_root / ".jobs" / "logs"
        if jobs_root.is_dir():
            for path in jobs_root.glob("*.log"):
                if path.is_file():
                    candidates.append((f"jobs/{path.name}", path))
        return sorted(
            candidates,
            key=lambda item: item[1].stat().st_mtime,
            reverse=True,
        )


def _tail_lines(path: Path, maximum: int) -> tuple[list[str], bool]:
    size = path.stat().st_size
    with path.open("rb") as stream:
        if size > MAX_TAIL_BYTES:
            stream.seek(-MAX_TAIL_BYTES, 2)
        payload = stream.read(MAX_TAIL_BYTES)
    text = payload.decode("utf-8", errors="replace")
    lines = text.splitlines()
    truncated = size > MAX_TAIL_BYTES or len(lines) > maximum
    return [redact_sensitive_text(line) for line in lines[-maximum:]], truncated


def _modified_at(path: Path) -> str:
    return (
        datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sanitize_payload(
    value: Any,
    *,
    base_dir: Path,
    anonymize_paths: bool,
) -> Any:
    if isinstance(value, str):
        return _sanitize_text(
            value,
            base_dir=base_dir,
            anonymize_paths=anonymize_paths,
        )
    if isinstance(value, dict):
        return {
            str(key): _sanitize_payload(
                child,
                base_dir=base_dir,
                anonymize_paths=anonymize_paths,
            )
            for key, child in value.items()
            if str(key).casefold() not in {"api_key", "text_api_key", "tts_api_key"}
        }
    if isinstance(value, list):
        return [
            _sanitize_payload(
                child,
                base_dir=base_dir,
                anonymize_paths=anonymize_paths,
            )
            for child in value
        ]
    return value


def _sanitize_text(
    value: str,
    *,
    base_dir: Path,
    anonymize_paths: bool,
) -> str:
    text = redact_sensitive_text(value)
    if not anonymize_paths:
        return text
    replacements = (
        (str(Path.home()), "%USERPROFILE%"),
        (str(base_dir.resolve(strict=False)), "%TOYOUGEN_DATA%"),
    )
    for raw, replacement in replacements:
        if raw:
            text = text.replace(raw, replacement)
            text = text.replace(raw.replace("\\", "/"), replacement)
    text = re.sub(
        r"(?i)[A-Z]:[\\/]Users[\\/][^\\/\s]+",
        "%USERPROFILE%",
        text,
    )
    return text
