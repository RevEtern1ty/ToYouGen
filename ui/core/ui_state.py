"""Track the topic selection and execution state of the desktop interface."""

from __future__ import annotations

from dataclasses import dataclass


STATUS_NOT_STARTED = "not started"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_ERROR = "error"


@dataclass
class UiState:
    status: str = STATUS_NOT_STARTED
    last_command: str = ""
