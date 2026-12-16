"""Locate matching FFmpeg and ffprobe executables on the current system."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

from core.infrastructure.storage.paths import RUNTIME_ROOT, SOURCE_DIR, STATE_DIR


_Runner = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class MediaToolResolution:
    status: str
    source: str | None
    ffmpeg_path: str | None
    ffprobe_path: str | None
    ffmpeg_version: str | None
    ffprobe_version: str | None
    checked_candidates: tuple[dict[str, str | None], ...]
    error: str | None = None

    @property
    def ready(self) -> bool:
        return self.status == "READY"

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class MediaToolResolver:
    """Resolve and smoke-probe one coherent FFmpeg/ffprobe pair."""

    def __init__(
        self,
        *,
        explicit_ffmpeg: str | None = None,
        explicit_ffprobe: str | None = None,
        environment: Mapping[str, str] | None = None,
        application_roots: Sequence[Path] | None = None,
        path_lookup: Callable[[str], str | None] | None = None,
        runner: _Runner | None = None,
        timeout_sec: float = 5.0,
    ) -> None:
        self.explicit_ffmpeg = explicit_ffmpeg
        self.explicit_ffprobe = explicit_ffprobe
        self.environment = dict(os.environ if environment is None else environment)
        self.application_roots = tuple(
            application_roots
            or (
                STATE_DIR / "tools",
                RUNTIME_ROOT / "tools",
                SOURCE_DIR / "tools",
                SOURCE_DIR / "bin",
            )
        )
        self.path_lookup = path_lookup or shutil.which
        self.runner = runner or subprocess.run
        self.timeout_sec = float(timeout_sec)

    def resolve(self, *, probe: bool = True) -> MediaToolResolution:
        checked: list[dict[str, str | None]] = []
        for source, ffmpeg, ffprobe, strict in self._candidates():
            record = {
                "source": source,
                "ffmpeg_path": ffmpeg,
                "ffprobe_path": ffprobe,
            }
            checked.append(record)
            if not ffmpeg or not ffprobe:
                if strict:
                    return self._failure(
                        "INVALID",
                        source,
                        checked,
                        "configured FFmpeg and ffprobe must both exist",
                    )
                continue
            ffmpeg_path = self._existing(ffmpeg)
            ffprobe_path = self._existing(ffprobe)
            if ffmpeg_path is None or ffprobe_path is None:
                if strict:
                    return self._failure(
                        "INVALID",
                        source,
                        checked,
                        "configured FFmpeg or ffprobe executable does not exist",
                    )
                continue
            if not probe:
                return MediaToolResolution(
                    status="READY",
                    source=source,
                    ffmpeg_path=ffmpeg_path,
                    ffprobe_path=ffprobe_path,
                    ffmpeg_version=None,
                    ffprobe_version=None,
                    checked_candidates=tuple(checked),
                )
            try:
                ffmpeg_version = self._probe(ffmpeg_path, "ffmpeg")
                ffprobe_version = self._probe(ffprobe_path, "ffprobe")
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                if strict:
                    return self._failure(
                        "INVALID",
                        source,
                        checked,
                        str(exc),
                    )
                continue
            return MediaToolResolution(
                status="READY",
                source=source,
                ffmpeg_path=ffmpeg_path,
                ffprobe_path=ffprobe_path,
                ffmpeg_version=ffmpeg_version,
                ffprobe_version=ffprobe_version,
                checked_candidates=tuple(checked),
            )
        return self._failure(
            "UNAVAILABLE",
            None,
            checked,
            "FFmpeg and ffprobe were not found in configured, environment, "
            "application-local, or PATH locations",
        )

    def _candidates(self):
        explicit = self.explicit_ffmpeg
        if explicit and explicit.casefold() != "ffmpeg":
            yield (
                "explicit",
                explicit,
                self.explicit_ffprobe or _neighbor(explicit, "ffprobe"),
                True,
            )
        env_ffmpeg = self.environment.get("TOYOUGEN_FFMPEG_PATH")
        env_ffprobe = self.environment.get("TOYOUGEN_FFPROBE_PATH")
        if env_ffmpeg or env_ffprobe:
            yield (
                "environment",
                env_ffmpeg,
                env_ffprobe or (
                    _neighbor(env_ffmpeg, "ffprobe") if env_ffmpeg else None
                ),
                True,
            )
        for root in self.application_roots:
            for directory in _tool_directories(Path(root)):
                yield (
                    "application_local",
                    str(directory / _tool_name("ffmpeg")),
                    str(directory / _tool_name("ffprobe")),
                    False,
                )
        yield (
            "path",
            self.path_lookup("ffmpeg"),
            self.path_lookup("ffprobe"),
            False,
        )

    def _existing(self, value: str) -> str | None:
        candidate = Path(value)
        if candidate.is_file():
            return str(candidate.resolve())
        located = self.path_lookup(value)
        return str(Path(located).resolve()) if located else None

    def _probe(self, executable: str, expected: str) -> str:
        completed = self.runner(
            [executable, "-version"],
            capture_output=True,
            check=False,
            shell=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=self.timeout_sec,
        )
        if completed.returncode != 0:
            raise ValueError(
                f"{expected} version probe failed with exit code "
                f"{completed.returncode}"
            )
        line = (completed.stdout or "").splitlines()
        first = line[0].strip() if line else ""
        if expected not in first.casefold():
            raise ValueError(f"{expected} version probe returned unexpected output")
        return first

    @staticmethod
    def _failure(
        status: str,
        source: str | None,
        checked: list[dict[str, str | None]],
        error: str,
    ) -> MediaToolResolution:
        return MediaToolResolution(
            status=status,
            source=source,
            ffmpeg_path=None,
            ffprobe_path=None,
            ffmpeg_version=None,
            ffprobe_version=None,
            checked_candidates=tuple(checked),
            error=error,
        )


def _tool_directories(root: Path) -> tuple[Path, ...]:
    if not root.is_dir():
        return ()
    candidates = [root, root / "bin"]
    candidates.extend(path / "bin" for path in sorted(root.glob("ffmpeg-*")))
    return tuple(dict.fromkeys(candidates))


def _neighbor(configured: str, tool: str) -> str:
    path = Path(configured)
    return str(path.with_name(_tool_name(tool)))


def _tool_name(tool: str) -> str:
    return f"{tool}.exe" if os.name == "nt" else tool
