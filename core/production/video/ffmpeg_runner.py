"""Run FFmpeg commands using argument arrays and capture process results."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from core.production.video.tool_resolver import MediaToolResolver
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class CommandResult:
    arguments: tuple[str, ...]
    exit_code: int
    stdout: str
    stderr: str


class FFmpegUnavailableError(ValidationError):
    pass


class FFmpegRunner:
    def __init__(
        self,
        *,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        timeout_sec: float = 1800.0,
    ) -> None:
        if not isinstance(timeout_sec, (int, float)) or timeout_sec <= 0:
            raise ValidationError("FFmpeg timeout_sec must be positive")
        if ffmpeg_path == "ffmpeg" and ffprobe_path == "ffprobe":
            resolution = MediaToolResolver().resolve()
            if resolution.ready:
                ffmpeg_path = resolution.ffmpeg_path or ffmpeg_path
                ffprobe_path = resolution.ffprobe_path or ffprobe_path
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.timeout_sec = float(timeout_sec)

    def available(self) -> bool:
        return self._locate(self.ffmpeg_path) is not None and self._locate(
            self.ffprobe_path
        ) is not None

    def version(self) -> str:
        executable = self.ffmpeg_executable()
        result = self.run((executable, "-version"))
        if result.exit_code != 0:
            raise FFmpegUnavailableError(
                result.stderr.strip() or "FFmpeg version probe failed"
            )
        first_line = result.stdout.splitlines()[0] if result.stdout else ""
        if not first_line.strip():
            raise FFmpegUnavailableError("FFmpeg returned an empty version")
        return first_line.strip()

    def probe_version(self) -> str:
        executable = self.ffprobe_executable()
        result = self.run((executable, "-version"))
        if result.exit_code != 0:
            raise FFmpegUnavailableError(
                result.stderr.strip() or "ffprobe version probe failed"
            )
        first_line = result.stdout.splitlines()[0] if result.stdout else ""
        if not first_line.strip():
            raise FFmpegUnavailableError("ffprobe returned an empty version")
        return first_line.strip()

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path | None = None,
    ) -> CommandResult:
        args = _argument_array(arguments)
        try:
            completed = subprocess.run(
                list(args),
                cwd=str(cwd) if cwd is not None else None,
                capture_output=True,
                check=False,
                shell=False,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_sec,
            )
        except FileNotFoundError as exc:
            raise FFmpegUnavailableError(
                f"media tool is unavailable: {args[0]}"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ValidationError(
                f"media command timed out after {self.timeout_sec:g} seconds"
            ) from exc
        return CommandResult(
            arguments=args,
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )

    def probe(self, path: Path) -> dict[str, Any]:
        executable = self.ffprobe_executable()
        result = self.run(
            (
                executable,
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(path),
            )
        )
        if result.exit_code != 0:
            raise ValidationError(
                "ffprobe failed: " + (result.stderr.strip() or "unknown error")
            )
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ValidationError("ffprobe returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ValidationError("ffprobe JSON root must be an object")
        return payload

    def ffmpeg_executable(self) -> str:
        return self._require(self.ffmpeg_path, "FFmpeg")

    def ffprobe_executable(self) -> str:
        return self._require(self.ffprobe_path, "ffprobe")

    @staticmethod
    def _locate(configured: str) -> str | None:
        candidate = Path(configured)
        if candidate.is_file():
            return str(candidate.resolve())
        return shutil.which(configured)

    def _require(self, configured: str, label: str) -> str:
        located = self._locate(configured)
        if located is None:
            raise FFmpegUnavailableError(f"{label} is unavailable: {configured}")
        return located


def _argument_array(arguments: Sequence[str]) -> tuple[str, ...]:
    if isinstance(arguments, (str, bytes)):
        raise ValidationError("media command must be an argument array")
    result = tuple(arguments)
    if not result or not all(isinstance(item, str) and item for item in result):
        raise ValidationError("media command arguments must be non-empty strings")
    if any("\x00" in item for item in result):
        raise ValidationError("media command arguments cannot contain NUL")
    return result
