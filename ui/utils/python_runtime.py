"""Choose the Python interpreter used to launch CLI subprocesses."""

from __future__ import annotations

import sys
from pathlib import Path


def resolve_python_executable(project_root: Path) -> tuple[str, bool]:
    venv_python_candidates = (
        project_root / ".venv" / "Scripts" / "python.exe",
        project_root / ".venv" / "bin" / "python",
    )

    for candidate in venv_python_candidates:
        if candidate.exists():
            return str(candidate), True

    return sys.executable, False


def resolve_cli_command_args(args: list[str], project_root: Path) -> tuple[list[str], str, bool]:
    python_executable, used_venv = resolve_python_executable(project_root)

    if len(args) >= 3 and args[1:3] == ["-m", "cli.main"]:
        return [python_executable, *args[1:]], python_executable, used_venv

    return args, python_executable, used_venv
