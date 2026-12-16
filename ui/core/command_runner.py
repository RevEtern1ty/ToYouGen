"""Run desktop CLI requests and capture their output and exit status."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

from ui.core.command_builder import CliCommand
from ui.utils.paths import BASE_DIR
from ui.utils.python_runtime import resolve_cli_command_args


@dataclass(frozen=True)
class CommandResult:
    command: str
    returncode: int
    output: str

    @property
    def success(self) -> bool:
        return self.returncode == 0


def run_cli_command(command: CliCommand, timeout_sec: int = 600) -> CommandResult:
    args, _, _ = resolve_cli_command_args(command.args, BASE_DIR)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    completed = subprocess.run(
        args,
        cwd=BASE_DIR,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=env,
        timeout=timeout_sec,
    )

    return CommandResult(
        command=format_command(args),
        returncode=completed.returncode,
        output="".join([completed.stdout, completed.stderr]),
    )


def format_command(command: list[str]) -> str:
    return " ".join(quote(part) for part in command)


def quote(value: str) -> str:
    return f'"{value}"' if " " in value else value
