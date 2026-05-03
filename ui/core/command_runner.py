from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

from ui.core.command_builder import CliCommand
from ui.utils.paths import BASE_DIR


@dataclass(frozen=True)
class CommandResult:
    command: str
    returncode: int
    output: str

    @property
    def success(self) -> bool:
        return self.returncode == 0


def run_cli_command(command: CliCommand, timeout_sec: int = 600) -> CommandResult:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    completed = subprocess.run(
        command.args,
        cwd=BASE_DIR,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=env,
        timeout=timeout_sec,
    )

    return CommandResult(
        command=command.display,
        returncode=completed.returncode,
        output="".join([completed.stdout, completed.stderr]),
    )
