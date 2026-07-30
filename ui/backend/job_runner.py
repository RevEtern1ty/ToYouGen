from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from uuid import uuid4

from ui.backend.command_runner import (
    PROJECT_ROOT,
    TIMEOUT_SECONDS,
    add_dependency_hint,
    as_text,
    format_command,
)
from ui.utils.python_runtime import resolve_cli_command_args


TERMINAL_STATUSES = frozenset({"succeeded", "failed", "cancelled", "timeout"})


@dataclass
class JobRecord:
    job_id: str
    args: list[str]
    python_executable: str
    used_venv: bool
    cwd: str
    status: str = "running"
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    duration_sec: float | None = None
    cancel_requested: bool = False
    process: subprocess.Popen | None = field(default=None, repr=False, compare=False)

    @property
    def command(self) -> str:
        return format_command(self.args)

    @property
    def success(self) -> bool:
        return self.status == "succeeded" and self.returncode == 0

    @property
    def output(self) -> str:
        return "".join([self.stdout, self.stderr])

    def to_dict(self) -> dict[str, object]:
        return {
            "job_id": self.job_id,
            "status": self.status,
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
            "cancel_requested": self.cancel_requested,
        }


_JOBS: dict[str, JobRecord] = {}
_LOCK = threading.Lock()


def start_job(args: list[str], timeout_seconds: int = TIMEOUT_SECONDS) -> JobRecord:
    resolved_args, python_executable, used_venv = resolve_cli_command_args(
        args,
        PROJECT_ROOT,
    )
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    process = subprocess.Popen(
        resolved_args,
        cwd=PROJECT_ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    job = JobRecord(
        job_id=f"job_{uuid4().hex[:12]}",
        args=resolved_args,
        python_executable=python_executable,
        used_venv=used_venv,
        cwd=str(PROJECT_ROOT),
        process=process,
    )
    with _LOCK:
        _JOBS[job.job_id] = job
    thread = threading.Thread(
        target=_finish_job,
        args=(job.job_id, timeout_seconds),
        daemon=True,
    )
    thread.start()
    return job


def list_jobs() -> list[JobRecord]:
    with _LOCK:
        return sorted(_JOBS.values(), key=lambda job: job.started_at, reverse=True)


def get_job(job_id: str) -> JobRecord | None:
    with _LOCK:
        return _JOBS.get(job_id)


def cancel_job(job_id: str) -> JobRecord | None:
    with _LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return None
        if job.status in TERMINAL_STATUSES:
            return job
        job.cancel_requested = True
        process = job.process

    if process and process.poll() is None:
        process.terminate()
    return job


def _finish_job(job_id: str, timeout_seconds: int) -> None:
    job = get_job(job_id)
    if not job or not job.process:
        return

    started = time.perf_counter()
    try:
        stdout, stderr = job.process.communicate(timeout=timeout_seconds)
        returncode = job.process.returncode
        status = _status_for_returncode(returncode, job.cancel_requested)
    except subprocess.TimeoutExpired as exc:
        job.process.kill()
        stdout, stderr = job.process.communicate()
        stdout = "".join([as_text(exc.stdout), as_text(stdout)])
        stderr = "".join(
            [
                as_text(exc.stderr),
                as_text(stderr),
                f"\nCommand timed out after {timeout_seconds} seconds.",
            ]
        ).lstrip()
        returncode = 124
        status = "timeout"

    duration = time.perf_counter() - started
    with _LOCK:
        current = _JOBS.get(job_id)
        if not current:
            return
        current.stdout = as_text(stdout)
        current.stderr = add_dependency_hint(as_text(stderr))
        current.returncode = returncode
        current.status = status
        current.finished_at = time.time()
        current.duration_sec = duration
        current.process = None


def _status_for_returncode(returncode: int | None, cancel_requested: bool) -> str:
    if cancel_requested:
        return "cancelled"
    return "succeeded" if returncode == 0 else "failed"
