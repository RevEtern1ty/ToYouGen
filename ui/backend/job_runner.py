from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass

from core.service import job_service
from ui.backend.command_runner import (
    PROJECT_ROOT,
    TIMEOUT_SECONDS,
    add_dependency_hint,
    as_text,
)
from ui.utils.python_runtime import resolve_cli_command_args


@dataclass(frozen=True)
class JobRecord:
    data: dict

    @property
    def job_id(self) -> str:
        return str(self.data["id"])

    @property
    def status(self) -> str:
        return str(self.data["status"])

    @property
    def returncode(self) -> int | None:
        return self.data.get("returncode")

    @property
    def stdout(self) -> str:
        return job_service.job_logs(self.job_id, stream="stdout")["stdout"]

    @property
    def stderr(self) -> str:
        return job_service.job_logs(self.job_id, stream="stderr")["stderr"]

    def to_dict(self) -> dict:
        record = dict(self.data)
        record["job_id"] = record["id"]
        record["success"] = (
            record["status"] == job_service.JOB_STATUS_SUCCEEDED
            and record.get("returncode") == 0
        )
        record["cancel_requested"] = bool(record.get("cancel_requested_at"))
        return record


_PROCESSES: dict[str, subprocess.Popen] = {}
_CANCEL_REQUESTED: set[str] = set()
_LOCK = threading.Lock()
job_service.mark_interrupted_jobs()


def start_job(args: list[str], timeout_seconds: int = TIMEOUT_SECONDS) -> JobRecord:
    resolved_args, python_executable, used_venv = resolve_cli_command_args(
        args,
        PROJECT_ROOT,
    )
    topic = _topic_from_args(args)
    record = job_service.start_job(
        resolved_args,
        cwd=str(PROJECT_ROOT),
        python_executable=python_executable,
        used_venv=used_venv,
        topic=topic,
    )
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["TOYOUGEN_JOB_ID"] = record["id"]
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
    job_service.attach_job_pid(record["id"], process.pid)
    job_service.update_job_progress(
        record["id"],
        current=0,
        total=1,
        message="Running",
    )
    with _LOCK:
        _PROCESSES[record["id"]] = process
    threading.Thread(
        target=_finish_job,
        args=(record["id"], timeout_seconds),
        daemon=True,
    ).start()
    return get_job(record["id"])


def list_jobs() -> list[JobRecord]:
    return [
        JobRecord(record)
        for record in job_service.list_jobs(limit=200)["jobs"]
    ]


def get_job(job_id: str) -> JobRecord | None:
    try:
        with _LOCK:
            active = job_id in _PROCESSES
        if active:
            return JobRecord(job_service.read_job_record(job_id))
        return JobRecord(job_service.job_status(job_id))
    except Exception:
        return None


def cancel_job(job_id: str) -> JobRecord | None:
    with _LOCK:
        _CANCEL_REQUESTED.add(job_id)
    try:
        job_service.cancel_job(job_id)
    except Exception:
        with _LOCK:
            _CANCEL_REQUESTED.discard(job_id)
        return None
    with _LOCK:
        process = _PROCESSES.get(job_id)
    if process is not None and process.poll() is None:
        process.terminate()
    return get_job(job_id)


def _finish_job(job_id: str, timeout_seconds: int) -> None:
    with _LOCK:
        process = _PROCESSES.get(job_id)
    if process is None:
        return
    started = time.perf_counter()
    status = None
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
        returncode = int(process.returncode or 0)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        stdout_after_kill, stderr_after_kill = process.communicate()
        stdout = "".join([as_text(exc.stdout), as_text(stdout_after_kill)])
        stderr = "".join(
            [
                as_text(exc.stderr),
                as_text(stderr_after_kill),
                f"\nCommand timed out after {timeout_seconds} seconds.",
            ]
        ).lstrip()
        returncode = 124
        status = job_service.JOB_STATUS_TIMED_OUT
    finally:
        with _LOCK:
            _PROCESSES.pop(job_id, None)
            cancel_requested = job_id in _CANCEL_REQUESTED
            _CANCEL_REQUESTED.discard(job_id)

    stderr = add_dependency_hint(as_text(stderr))
    if cancel_requested and returncode != 0:
        status = job_service.JOB_STATUS_CANCELLED
    job_service.finish_job(
        job_id,
        returncode=returncode,
        stdout=as_text(stdout),
        stderr=stderr,
        duration_sec=time.perf_counter() - started,
        status=status,
    )
    job_service.update_job_progress(
        job_id,
        current=1,
        total=1,
        message="Finished",
    )


def _topic_from_args(args: list[str]) -> str | None:
    for index, value in enumerate(args):
        if value in {"run", "regenerate", "quality", "export"}:
            if index + 1 < len(args):
                candidate = str(args[index + 1])
                if candidate not in {"downstream", "report", "validate", "fact-check"}:
                    return candidate
    return None
