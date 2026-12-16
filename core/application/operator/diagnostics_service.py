"""Collect local diagnostic information for troubleshooting."""

from __future__ import annotations

import os
import socket
import sys
import uuid
from pathlib import Path
from typing import Any, Callable

from core.application.operator.settings_service import OperatorSettingsService
from core.application.operator.release_service import ReleaseService
from core.infrastructure.storage.topic_registry import load_registry
from core.infrastructure.storage.path_policy import (
    PathBudget,
    make_parents,
    native_path,
    unlink_path,
)
from core.production.video.tool_resolver import MediaToolResolver
from core.service.environment_service import build_environment_report
from core.version import MINIMUM_PYTHON
from exceptions.validation import ValidationError


class DiagnosticsService:
    def __init__(self, settings: OperatorSettingsService | None = None) -> None:
        self.settings = settings or OperatorSettingsService()

    def run(self) -> dict[str, Any]:
        snapshot = self.settings.get_settings()
        values = snapshot["settings"]
        checks: list[dict[str, Any]] = []
        try:
            release = ReleaseService(self.settings).inspect()
            release_status = (
                "PASS" if release["status"] == "COMPATIBLE" else "WARN"
            )
            release_message = (
                f"ToYouGen {release['version']} / data schema "
                f"{release['data_schema_version']} / {release['status']}."
            )
        except ValidationError as exc:
            release_status = "FAIL"
            release_message = str(exc)
        checks.append(
            _check(
                "release_compatibility",
                "Release compatibility",
                release_status,
                release_message,
                "Run update.ps1; do not open newer application data with this release.",
            )
        )
        checks.append(
            _check(
                "python",
                "Python environment",
                "PASS" if sys.version_info[:2] >= MINIMUM_PYTHON else "FAIL",
                f"{sys.executable} / {sys.version.split()[0]}",
                "Run install.ps1 with Python 3.11 or newer.",
            )
        )
        dependency_errors = [
            check["message"]
            for check in build_environment_report()["checks"]
            if check["status"] == "error"
            and check["name"] not in {"python", "pytest"}
        ]
        checks.append(
            _check(
                "dependencies",
                "Project dependencies",
                "FAIL" if dependency_errors else "PASS",
                (
                    " / ".join(dependency_errors)
                    if dependency_errors
                    else "Required runtime package versions are installed."
                ),
                "Run install.ps1 to install the pinned release dependencies.",
            )
        )
        for field, label in (
            ("data_dir", "Data directory"),
            ("output_dir", "Output directory"),
            ("export_dir", "Export directory"),
            ("backup_dir", "Backup directory"),
        ):
            checks.append(self._directory_check(field, label, values[field]))
        path_diagnostics = [
            PathBudget().diagnose(
                self.settings.resolve_runtime_path(values[field], field)
            )
            for field in ("data_dir", "output_dir", "export_dir", "backup_dir")
        ]
        over_budget = [item for item in path_diagnostics if not item.within_budget]
        checks.append(
            _check(
                "path_budget",
                "Windows path budget",
                "WARN" if over_budget else "PASS",
                (
                    "; ".join(
                        f"{item.absolute_length}/{item.path_budget}: {item.path}"
                        for item in over_budget
                    )
                    if over_budget
                    else "Runtime roots are within the conservative path budget."
                ),
                "Choose a shorter application data root before media rendering.",
            )
        )

        media_tools = MediaToolResolver(
            explicit_ffmpeg=values["ffmpeg_path"],
            explicit_ffprobe=values["ffprobe_path"],
        ).resolve()
        checks.append(
            _check(
                "ffmpeg",
                "FFmpeg",
                "PASS" if media_tools.ready else "WARN",
                (
                    f"{media_tools.source}: {media_tools.ffmpeg_path}; "
                    f"ffprobe: {media_tools.ffprobe_path}"
                    if media_tools.ready
                    else str(media_tools.error)
                ),
                "Install FFmpeg or set its executable path in Settings.",
            )
        )
        privacy = snapshot.get("provider_privacy", {})
        privacy_blocked = privacy.get("scope") == "BLOCKED_LEGACY_REMOTE"
        text_ready = not privacy_blocked and (
            values["text_provider"] == "mock" or bool(
            values["text_model"] and values["text_endpoint"]
            )
        )
        checks.append(
            _check(
                "text_provider",
                "Text provider",
                "PASS" if text_ready else "FAIL",
                (
                    "Mock provider is ready; no secret is required."
                    if values["text_provider"] == "mock"
                    else f"{values['text_provider']} / {values['text_model']}"
                ),
                (
                    "Choose remote_http and confirm the displayed hostname; "
                    "legacy non-loopback local_http is blocked."
                    if privacy_blocked
                    else "Configure provider, endpoint, model, and secret in Settings."
                ),
            )
        )
        tts_ready = values["tts_provider"] != "not_configured"
        checks.append(
            _check(
                "tts_provider",
                "TTS provider",
                "PASS" if tts_ready else "WARN",
                (
                    values["tts_provider"]
                    if tts_ready
                    else "TTS is intentionally not configured yet."
                ),
                "Configure TTS in Settings before the audio production step.",
            )
        )
        checks.append(self._port_check(values["application_port"]))
        try:
            registry = load_registry(self.settings.topics_file)
            registry_status = "PASS"
            registry_message = f"{len(registry)} registry entries are readable."
        except ValidationError as exc:
            registry_status = "FAIL"
            registry_message = str(exc)
        checks.append(
            _check(
                "registry",
                "Project registry",
                registry_status,
                registry_message,
                "Open Recovery, inspect the registry, then rebuild it explicitly.",
            )
        )

        overall = "READY"
        if any(item["status"] == "FAIL" for item in checks):
            overall = "BLOCKED"
        elif any(item["status"] == "WARN" for item in checks):
            overall = "READY_WITH_WARNINGS"
        return {
            "status": overall,
            "first_run": not snapshot["initialized"],
            "checks": checks,
            "secret_status": snapshot["secret_status"],
            "release": release if release_status != "FAIL" else None,
            "media_tools": media_tools.to_dict(),
            "active_port": _active_port(),
        }

    def detect_media_tools(self) -> dict[str, Any]:
        values = self.settings.get_settings()["settings"]
        resolution = MediaToolResolver(
            explicit_ffmpeg=values["ffmpeg_path"],
            explicit_ffprobe=values["ffprobe_path"],
        ).resolve()
        if not resolution.ready:
            discovery_environment = dict(os.environ)
            discovery_environment.pop("TOYOUGEN_FFMPEG_PATH", None)
            discovery_environment.pop("TOYOUGEN_FFPROBE_PATH", None)
            resolution = MediaToolResolver(
                environment=discovery_environment,
            ).resolve()
        saved = False
        if resolution.ready:
            self.settings.update_settings(
                {
                    "ffmpeg_path": resolution.ffmpeg_path,
                    "ffprobe_path": resolution.ffprobe_path,
                }
            )
            saved = True
        return {**resolution.to_dict(), "saved": saved}

    def browse_media_tools(
        self,
        selector: Callable[[], str | None] | None = None,
    ) -> dict[str, Any]:
        selected = (selector or _select_ffmpeg_executable)()
        if not selected:
            return {"status": "CANCELLED", "saved": False}
        ffmpeg_path = Path(selected)
        if ffmpeg_path.name.casefold() not in {"ffmpeg", "ffmpeg.exe"}:
            raise ValidationError("select the FFmpeg executable")
        ffprobe_name = "ffprobe.exe" if ffmpeg_path.suffix.casefold() == ".exe" else "ffprobe"
        ffprobe_path = ffmpeg_path.with_name(ffprobe_name)
        resolution = MediaToolResolver(
            explicit_ffmpeg=str(ffmpeg_path),
            explicit_ffprobe=str(ffprobe_path),
        ).resolve()
        if not resolution.ready:
            raise ValidationError(resolution.error or "FFmpeg validation failed")
        self.settings.update_settings(
            {
                "ffmpeg_path": resolution.ffmpeg_path,
                "ffprobe_path": resolution.ffprobe_path,
            }
        )
        return {**resolution.to_dict(), "saved": True}

    def _directory_check(
        self,
        field: str,
        label: str,
        raw_path: str,
    ) -> dict[str, Any]:
        path = self.settings.resolve_runtime_path(raw_path, field)
        marker = path / f".write-check-{uuid.uuid4().hex}"
        try:
            make_parents(path)
            Path(native_path(marker)).write_text("ok", encoding="utf-8")
            unlink_path(marker)
        except OSError as exc:
            return _check(
                field,
                label,
                "FAIL",
                f"Not writable: {exc}",
                "Choose a writable directory inside the application data root.",
            )
        return _check(
            field,
            label,
            "PASS",
            str(path),
            "No action required.",
        )

    @staticmethod
    def _port_check(port: int) -> dict[str, Any]:
        active_port = os.environ.get("TOYOUGEN_ACTIVE_PORT")
        if active_port == str(port):
            return _check(
                "application_port",
                "Application port",
                "PASS",
                f"Port {port} is serving this ToYouGen instance.",
                "No action required.",
            )
        available = _port_available(port)
        return _check(
            "application_port",
            "Application port",
            "PASS" if available else "WARN",
            (
                f"Port {port} is available."
                if available
                else f"Port {port} is occupied by another process."
            ),
            "Choose another port in Settings or stop the conflicting process.",
        )


def _port_available(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", port))
    except OSError:
        return False
    return True


def _active_port() -> int | None:
    value = os.environ.get("TOYOUGEN_ACTIVE_PORT")
    try:
        return int(value) if value else None
    except ValueError:
        return None


def _select_ffmpeg_executable() -> str | None:
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError as exc:
        raise ValidationError("the native file picker is unavailable") from exc
    root = tkinter.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
        selected = filedialog.askopenfilename(
            title="Select FFmpeg executable",
            filetypes=(("FFmpeg executable", "ffmpeg.exe"), ("All files", "*.*")),
        )
        return selected or None
    finally:
        root.destroy()


def _check(
    key: str,
    label: str,
    status: str,
    message: str,
    action: str,
) -> dict[str, str]:
    return {
        "key": key,
        "label": label,
        "status": status,
        "message": message,
        "action": action,
    }
