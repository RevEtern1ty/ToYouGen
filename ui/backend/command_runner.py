"""Run batch commands on behalf of the local server and capture their output."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from ui.utils.python_runtime import resolve_cli_command_args


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_SECONDS = 600
YAML_MISSING_HINT = (
    "The UI command runner is using a Python interpreter without PyYAML. "
    "Ensure the project .venv exists and dependencies are installed: "
    ".\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt"
)


@dataclass(frozen=True)
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration_sec: float
    python_executable: str
    used_venv: bool
    cwd: str

    @property
    def command(self) -> str:
        return format_command(self.args)

    @property
    def success(self) -> bool:
        return self.returncode == 0

    @property
    def output(self) -> str:
        return "".join([self.stdout, self.stderr])

    def to_dict(self) -> dict[str, object]:
        return {
            "success": self.success,
            "command": self.command,
            "python_executable": self.python_executable,
            "used_venv": self.used_venv,
            "cwd": self.cwd,
            "returncode": self.returncode,
            "duration_sec": self.duration_sec,
            "output": self.output,
            "stdout": self.stdout,
            "stderr": self.stderr,
        }


def run_command(args: list[str], timeout_seconds: int = TIMEOUT_SECONDS) -> CommandResult:
    resolved_args, python_executable, used_venv = resolve_cli_command_args(args, PROJECT_ROOT)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    started_at = time.perf_counter()

    try:
        completed = subprocess.run(
            resolved_args,
            cwd=PROJECT_ROOT,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            env=env,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        duration_sec = time.perf_counter() - started_at
        stdout = as_text(exc.stdout)
        stderr = add_dependency_hint("".join(
            [
                as_text(exc.stderr),
                f"\nCommand timed out after {timeout_seconds} seconds.",
            ]
        ).lstrip())
        return CommandResult(
            args=resolved_args,
            returncode=124,
            stdout=stdout,
            stderr=stderr,
            duration_sec=duration_sec,
            python_executable=python_executable,
            used_venv=used_venv,
            cwd=str(PROJECT_ROOT),
        )

    duration_sec = time.perf_counter() - started_at

    return CommandResult(
        args=resolved_args,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=add_dependency_hint(completed.stderr),
        duration_sec=duration_sec,
        python_executable=python_executable,
        used_venv=used_venv,
        cwd=str(PROJECT_ROOT),
    )


def as_text(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def format_command(command: list[str]) -> str:
    return " ".join(quote(part) for part in command)


def quote(value: str) -> str:
    return f'"{value}"' if " " in value else value


def add_dependency_hint(stderr: str) -> str:
    if "ModuleNotFoundError: No module named 'yaml'" not in stderr:
        return stderr

    if YAML_MISSING_HINT in stderr:
        return stderr

    return "\n\n".join([stderr.rstrip(), YAML_MISSING_HINT]).lstrip()
