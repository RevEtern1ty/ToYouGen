from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TIMEOUT_SECONDS = 600


@dataclass(frozen=True)
class CommandResult:
    args: list[str]
    returncode: int
    output: str

    @property
    def command(self) -> str:
        return format_command(self.args)

    @property
    def success(self) -> bool:
        return self.returncode == 0

    def to_dict(self) -> dict[str, object]:
        return {
            "success": self.success,
            "returncode": self.returncode,
            "command": self.command,
            "output": self.output,
        }


def run_command(args: list[str], timeout_seconds: int = TIMEOUT_SECONDS) -> CommandResult:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    try:
        completed = subprocess.run(
            args,
            cwd=PROJECT_ROOT,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            env=env,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        output = "".join(
            [
                as_text(exc.stdout),
                as_text(exc.stderr),
                f"\nCommand timed out after {timeout_seconds} seconds.",
            ]
        ).lstrip()
        return CommandResult(args=args, returncode=124, output=output)

    return CommandResult(
        args=args,
        returncode=completed.returncode,
        output="".join([completed.stdout, completed.stderr]),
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
