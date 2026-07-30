from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.infrastructure.storage.paths import BASE_DIR, OUTPUT_DIR, ensure_within_root
from exceptions.validation import ValidationError


JOBS_DIR = OUTPUT_DIR / ".jobs"
JOB_ID_PREFIX = "job"
JOB_STATUS_QUEUED = "queued"
JOB_STATUS_RUNNING = "running"
JOB_STATUS_SUCCEEDED = "succeeded"
JOB_STATUS_FAILED = "failed"
JOB_STATUS_TIMED_OUT = "timed_out"
JOB_STATUS_CANCEL_REQUESTED = "cancel_requested"
JOB_STATUS_CANCELLED = "cancelled"
JOB_STATUS_INTERRUPTED = "interrupted"
LEGACY_JOB_STATUS_LOST = "lost"
TERMINAL_STATUSES = {
    JOB_STATUS_SUCCEEDED,
    JOB_STATUS_FAILED,
    JOB_STATUS_TIMED_OUT,
    JOB_STATUS_CANCELLED,
    JOB_STATUS_INTERRUPTED,
    LEGACY_JOB_STATUS_LOST,
}
RETRY_TIMEOUT_SECONDS = 600
BLOCKED_RETRY_COMMANDS = {"clean", "delete"}


def start_job(
    args: list[str],
    *,
    cwd: str,
    python_executable: str,
    used_venv: bool,
    topic: str | None = None,
    operation: str | None = None,
    target: str | None = None,
    retry_of: str | None = None,
    attempt: int = 1,
) -> dict[str, Any]:
    job_id = new_job_id()
    job_dir = job_path(job_id)
    job_dir.mkdir(parents=True, exist_ok=False)

    now = utc_now()
    attempt_number = max(1, int(attempt))
    record = {
        "id": job_id,
        "status": JOB_STATUS_QUEUED,
        "args": list(args),
        "command": format_command(args),
        "cwd": cwd,
        "python_executable": python_executable,
        "used_venv": used_venv,
        "topic": topic,
        "operation": operation or _operation_from_args(args),
        "target": target or topic,
        "retry_of": retry_of,
        "attempt": attempt_number,
        "retry_count": attempt_number - 1,
        "pid": None,
        "returncode": None,
        "created_at": now,
        "requested_at": now,
        "started_at": None,
        "finished_at": None,
        "completed_at": None,
        "duration_sec": None,
        "stdout_path": "stdout.txt",
        "stderr_path": "stderr.txt",
        "log_reference": {
            "stdout": "stdout.txt",
            "stderr": "stderr.txt",
        },
        "cancel_requested_at": None,
        "cancel_message": None,
        "current_stage": "queued",
        "result_revisions": [],
        "error": None,
        "progress": {
            "current": 0,
            "total": None,
            "percent": 0,
            "message": "Queued",
            "updated_at": now,
        },
    }
    write_job_record(record)
    atomic_write_text(job_dir / "stdout.txt", "")
    atomic_write_text(job_dir / "stderr.txt", "")
    return record


def attach_job_pid(job_id: str, pid: int) -> dict[str, Any]:
    record = read_job_record(job_id)
    if record["status"] not in {
        JOB_STATUS_QUEUED,
        JOB_STATUS_RUNNING,
        JOB_STATUS_CANCEL_REQUESTED,
    }:
        return record
    record["pid"] = int(pid)
    if record["status"] != JOB_STATUS_CANCEL_REQUESTED:
        record["status"] = JOB_STATUS_RUNNING
        record["current_stage"] = "running"
    record["started_at"] = record.get("started_at") or utc_now()
    write_job_record(record)
    return record


def finish_job(
    job_id: str,
    *,
    returncode: int,
    stdout: str,
    stderr: str,
    duration_sec: float,
    status: str | None = None,
    result_revisions: list[str] | None = None,
) -> dict[str, Any]:
    record = read_job_record(job_id)
    if status is None:
        status = JOB_STATUS_SUCCEEDED if returncode == 0 else JOB_STATUS_FAILED
    if record.get("status") == JOB_STATUS_CANCEL_REQUESTED and status != JOB_STATUS_SUCCEEDED:
        status = JOB_STATUS_CANCELLED

    completed_at = utc_now()
    error = _structured_job_error(status, int(returncode), stderr)
    resolved_result_revisions = (
        list(result_revisions)
        if result_revisions is not None
        else list(record.get("result_revisions") or [])
    )
    if not resolved_result_revisions:
        resolved_result_revisions = _discover_result_revisions(
            job_id,
            record.get("topic"),
        )
    record.update(
        {
            "status": status,
            "returncode": int(returncode),
            "started_at": record.get("started_at") or record.get("requested_at") or completed_at,
            "finished_at": completed_at,
            "completed_at": completed_at,
            "duration_sec": float(duration_sec),
            "current_stage": status,
            "result_revisions": resolved_result_revisions,
            "error": error,
        }
    )
    job_dir = job_path(job_id)
    atomic_write_text(job_dir / "stdout.txt", stdout)
    atomic_write_text(job_dir / "stderr.txt", stderr)
    write_job_record(record)
    return record


def update_job_progress(
    job_id: str,
    *,
    current: int,
    total: int | None = None,
    message: str = "",
) -> dict[str, Any]:
    record = read_job_record(job_id)
    if record["status"] in TERMINAL_STATUSES:
        return record
    current_value = max(0, int(current))
    total_value = max(1, int(total)) if total is not None else None
    if total_value is not None:
        current_value = min(current_value, total_value)
        percent = round(current_value * 100 / total_value)
    else:
        percent = 0
    record["progress"] = {
        "current": current_value,
        "total": total_value,
        "percent": percent,
        "message": str(message or ""),
        "updated_at": utc_now(),
    }
    record["current_stage"] = str(message or record.get("current_stage") or "")
    write_job_record(record)
    return record


def append_job_log(job_id: str, text: str, *, stream: str = "stdout") -> None:
    stream = validate_stream(stream)
    if stream == "all":
        raise ValidationError("Cannot append to combined log stream.")
    path = ensure_within_root(
        job_path(job_id) / f"{stream}.txt",
        job_path(job_id),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as handle:
        handle.write(str(text))


def mark_interrupted_jobs() -> list[dict[str, Any]]:
    interrupted = []
    if not JOBS_DIR.exists():
        return interrupted
    for child in JOBS_DIR.iterdir():
        if not child.is_dir():
            continue
        try:
            before = read_job_record(child.name)
            before_status = before.get("status")
            if before_status == JOB_STATUS_QUEUED:
                after = _mark_job_interrupted(before)
            else:
                after = refresh_job_status(child.name)
        except ValidationError:
            continue
        if (
            before_status
            in {JOB_STATUS_QUEUED, JOB_STATUS_RUNNING, JOB_STATUS_CANCEL_REQUESTED}
            and after.get("status") in {JOB_STATUS_INTERRUPTED, JOB_STATUS_CANCELLED}
        ):
            interrupted.append(after)
    return interrupted


def list_jobs(*, limit: int = 20) -> dict[str, Any]:
    limit = max(1, min(int(limit), 200))
    records = []
    if JOBS_DIR.exists():
        for item in JOBS_DIR.iterdir():
            if not item.is_dir():
                continue
            try:
                records.append(refresh_job_status(item.name))
            except ValidationError:
                continue

    records.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return {
        "jobs_dir": str(JOBS_DIR),
        "count": len(records),
        "jobs": records[:limit],
    }


def job_status(job_id: str) -> dict[str, Any]:
    return refresh_job_status(job_id)


def job_logs(
    job_id: str,
    *,
    stream: str = "all",
    tail: int | None = None,
) -> dict[str, Any]:
    record = refresh_job_status(job_id)
    stream = validate_stream(stream)
    stdout = read_job_text(job_id, "stdout.txt") if stream in {"all", "stdout"} else ""
    stderr = read_job_text(job_id, "stderr.txt") if stream in {"all", "stderr"} else ""
    if tail is not None:
        tail = max(0, int(tail))
        stdout = tail_text(stdout, tail)
        stderr = tail_text(stderr, tail)
    return {
        "job": record,
        "stream": stream,
        "stdout": stdout,
        "stderr": stderr,
    }


def cancel_job(job_id: str) -> dict[str, Any]:
    record = read_job_record(job_id)
    if record["status"] in TERMINAL_STATUSES:
        record["cancel_message"] = f"Job is already {record['status']}."
        write_job_record(record)
        return record

    record["status"] = JOB_STATUS_CANCEL_REQUESTED
    record["cancel_requested_at"] = utc_now()
    record["current_stage"] = JOB_STATUS_CANCEL_REQUESTED
    pid = record.get("pid")
    record["cancel_message"] = (
        f"Cancellation requested for pid {pid}; process-tree termination is best effort."
        if isinstance(pid, int) and pid > 0
        else "Cancellation requested before a process pid was recorded."
    )
    write_job_record(record)
    if isinstance(pid, int) and pid > 0:
        terminate_pid(pid)
    return record


def retry_job(
    job_id: str,
    *,
    yes: bool = False,
    timeout_seconds: int = RETRY_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    original = refresh_job_status(job_id)
    if original["status"] not in TERMINAL_STATUSES:
        raise ValidationError(
            f"Only terminal jobs can be retried; job is {original['status']}."
        )
    if original["status"] == JOB_STATUS_SUCCEEDED and not yes:
        raise ValidationError("Retrying a succeeded job requires --yes.")

    args = validate_retry_args(original.get("args"), yes=yes)
    cwd = validate_retry_cwd(original.get("cwd"))
    python_executable = str(original.get("python_executable") or args[0])
    used_venv = bool(original.get("used_venv"))
    started_at = time.perf_counter()
    retried = start_job(
        args,
        cwd=str(cwd),
        python_executable=python_executable,
        used_venv=used_venv,
        topic=original.get("topic"),
        operation=original.get("operation"),
        target=original.get("target"),
        retry_of=original["id"],
        attempt=int(original.get("attempt") or 1) + 1,
    )
    retry_job_id = retried["id"]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["TOYOUGEN_JOB_ID"] = retry_job_id

    try:
        process = subprocess.Popen(
            args,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        attach_job_pid(retry_job_id, process.pid)
        stdout, stderr = process.communicate(timeout=timeout_seconds)
        duration_sec = time.perf_counter() - started_at
        retry_record = finish_job(
            retry_job_id,
            returncode=process.returncode,
            stdout=stdout,
            stderr=stderr,
            duration_sec=duration_sec,
        )
        return _retry_payload(original, retry_record, stdout, stderr)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        stdout_after_kill, stderr_after_kill = process.communicate()
        duration_sec = time.perf_counter() - started_at
        stdout = "".join([as_text(exc.stdout), as_text(stdout_after_kill)])
        stderr = "".join(
            [
                as_text(exc.stderr),
                as_text(stderr_after_kill),
                f"\nCommand timed out after {timeout_seconds} seconds.",
            ]
        ).lstrip()
        retry_record = finish_job(
            retry_job_id,
            returncode=124,
            stdout=stdout,
            stderr=stderr,
            duration_sec=duration_sec,
            status=JOB_STATUS_TIMED_OUT,
        )
        return _retry_payload(original, retry_record, stdout, stderr)
    except OSError as exc:
        duration_sec = time.perf_counter() - started_at
        stdout = ""
        stderr = str(exc)
        retry_record = finish_job(
            retry_job_id,
            returncode=127,
            stdout=stdout,
            stderr=stderr,
            duration_sec=duration_sec,
            status=JOB_STATUS_FAILED,
        )
        return _retry_payload(original, retry_record, stdout, stderr)


def format_job_list(report: dict[str, Any]) -> list[str]:
    lines = [f"Jobs | count={report['count']} | dir={report['jobs_dir']}"]
    for job in report["jobs"]:
        lines.append(
            f"- {job['id']} | {job['status']} | rc={job.get('returncode')} | "
            f"{job.get('command', '')}"
        )
    return lines


def format_job_status(record: dict[str, Any]) -> list[str]:
    return [
        f"Job: {record['id']}",
        f"Status: {record['status']}",
        f"Target: {record.get('target')}",
        f"PID: {record.get('pid')}",
        f"Return code: {record.get('returncode')}",
        f"Requested: {record.get('requested_at')}",
        f"Started: {record.get('started_at')}",
        f"Finished: {record.get('finished_at')}",
        f"Duration: {record.get('duration_sec')}",
        f"Stage: {record.get('current_stage')}",
        f"Command: {record.get('command', '')}",
        f"Cancel: {record.get('cancel_message') or 'none'}",
        f"Error: {record.get('error') or 'none'}",
    ]


def format_job_logs(report: dict[str, Any]) -> list[str]:
    lines = format_job_status(report["job"])
    if report["stream"] in {"all", "stdout"}:
        lines.extend(["", "STDOUT:", report["stdout"] or "(empty)"])
    if report["stream"] in {"all", "stderr"}:
        lines.extend(["", "STDERR:", report["stderr"] or "(empty)"])
    return lines


def format_job_retry(report: dict[str, Any]) -> list[str]:
    retried = report["retried_job"]
    original = report["retry_of"]
    lines = [
        f"Retried job: {original['id']}",
        f"New job: {retried['id']}",
        f"Status: {retried['status']}",
        f"Return code: {retried.get('returncode')}",
        f"Command: {retried.get('command', '')}",
    ]
    if report.get("stdout"):
        lines.extend(["", "STDOUT:", report["stdout"]])
    if report.get("stderr"):
        lines.extend(["", "STDERR:", report["stderr"]])
    return lines


def refresh_job_status(job_id: str) -> dict[str, Any]:
    record = read_job_record(job_id)
    if record["status"] in {JOB_STATUS_RUNNING, JOB_STATUS_CANCEL_REQUESTED}:
        pid = record.get("pid")
        if isinstance(pid, int) and pid > 0 and not pid_is_running(pid):
            record["status"] = (
                JOB_STATUS_CANCELLED
                if record["status"] == JOB_STATUS_CANCEL_REQUESTED
                else JOB_STATUS_INTERRUPTED
            )
            completed_at = record.get("completed_at") or utc_now()
            record["finished_at"] = record.get("finished_at") or completed_at
            record["completed_at"] = completed_at
            record["current_stage"] = record["status"]
            if record["status"] == JOB_STATUS_INTERRUPTED:
                record["error"] = {
                    "type": "process_interrupted",
                    "message": "Process stopped without reporting completion.",
                    "returncode": record.get("returncode"),
                }
            write_job_record(record)
    return record


def read_job_record(job_id: str) -> dict[str, Any]:
    path = job_path(job_id) / "job.json"
    if not path.exists() or not path.is_file():
        raise ValidationError(f"Job does not exist: {job_id}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Could not read job record: {job_id}") from exc
    if not isinstance(data, dict) or data.get("id") != job_id:
        raise ValidationError(f"Invalid job record: {job_id}")
    if data.get("status") == LEGACY_JOB_STATUS_LOST:
        data["status"] = JOB_STATUS_INTERRUPTED
        data["current_stage"] = JOB_STATUS_INTERRUPTED
    return data


def write_job_record(record: dict[str, Any]) -> None:
    job_id = validate_job_id(str(record.get("id") or ""))
    atomic_write_json(job_path(job_id) / "job.json", record)


def read_job_text(job_id: str, filename: str) -> str:
    path = ensure_within_root(job_path(job_id) / filename, job_path(job_id))
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ValidationError(f"Could not read job log: {job_id}/{filename}") from exc


def job_path(job_id: str) -> Path:
    job_id = validate_job_id(job_id)
    return ensure_within_root(JOBS_DIR / job_id, JOBS_DIR)


def validate_job_id(job_id: str) -> str:
    value = str(job_id or "").strip()
    if not value.startswith(f"{JOB_ID_PREFIX}-"):
        raise ValidationError("Invalid job id.")
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
    if any(char not in allowed for char in value):
        raise ValidationError("Invalid job id.")
    return value


def validate_stream(value: str) -> str:
    stream = str(value or "").strip()
    if stream not in {"all", "stdout", "stderr"}:
        raise ValidationError("Log stream must be one of: all, stdout, stderr.")
    return stream


def validate_retry_args(value: object, *, yes: bool) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValidationError("Job record does not contain retryable args.")
    args = [str(item) for item in value]
    if any(not item for item in args):
        raise ValidationError("Job record contains invalid command args.")

    tail = cli_command_tail(args)
    command = tail[0]
    if command in BLOCKED_RETRY_COMMANDS:
        raise ValidationError(f"Refusing to retry destructive command: {command}.")
    if command == "job" and len(tail) > 1 and tail[1] in {"cancel", "retry"}:
        raise ValidationError(f"Refusing to retry job {tail[1]} command.")
    if not yes and not is_read_only_cli_tail(tail):
        raise ValidationError("Retrying this command may modify files; pass --yes.")
    return args


def validate_retry_cwd(value: object) -> Path:
    cwd = Path(str(value or BASE_DIR)).resolve(strict=False)
    project_root = BASE_DIR.resolve(strict=False)
    if cwd != project_root:
        raise ValidationError("Refusing to retry a job from another working directory.")
    return project_root


def cli_command_tail(args: list[str]) -> list[str]:
    for index in range(0, len(args) - 2):
        if args[index] == "-m" and args[index + 1] == "cli.main":
            tail = args[index + 2 :]
            if not tail:
                raise ValidationError("Job command does not include a CLI action.")
            return tail
    raise ValidationError("Only ToYouGen CLI jobs can be retried.")


def is_read_only_cli_tail(tail: list[str]) -> bool:
    command = tail[0]
    if command in {"doctor", "health", "inspect", "list", "locks", "status"}:
        return True
    if command == "config":
        return len(tail) == 1 or (len(tail) > 1 and tail[1] in {"get", "validate"})
    if command == "job":
        return len(tail) > 1 and tail[1] in {"list", "logs", "status"}
    if command == "artifact":
        return len(tail) > 1 and tail[1] in {
            "current",
            "diff",
            "editable",
            "history",
            "stale",
            "tree",
        }
    if command == "prompt":
        return len(tail) > 1 and tail[1] in {"diff", "history", "validate"}
    if command == "regenerate":
        return "--plan" in tail
    if command == "run":
        return "--plan" in tail or "--dry-run" in tail
    if command == "export":
        return len(tail) > 1 and tail[1] == "readiness"
    if command == "quality":
        return len(tail) > 1 and tail[1] == "report"
    if command == "queue":
        return len(tail) > 1 and tail[1] == "list"
    return False


def new_job_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{JOB_ID_PREFIX}-{stamp}-{uuid4().hex[:12]}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def tail_text(text: str, line_count: int) -> str:
    if line_count <= 0:
        return ""
    lines = text.splitlines()
    return "\n".join(lines[-line_count:])


def as_text(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _mark_job_interrupted(record: dict[str, Any]) -> dict[str, Any]:
    completed_at = record.get("completed_at") or utc_now()
    record.update(
        {
            "status": JOB_STATUS_INTERRUPTED,
            "finished_at": record.get("finished_at") or completed_at,
            "completed_at": completed_at,
            "current_stage": JOB_STATUS_INTERRUPTED,
            "error": {
                "type": "process_interrupted",
                "message": "Application stopped before the process reported completion.",
                "returncode": record.get("returncode"),
            },
        }
    )
    write_job_record(record)
    return record


def _structured_job_error(
    status: str,
    returncode: int,
    stderr: str,
) -> dict[str, Any] | None:
    if status in {JOB_STATUS_SUCCEEDED, JOB_STATUS_CANCELLED}:
        return None
    message = next(
        (line.strip() for line in as_text(stderr).splitlines() if line.strip()),
        f"Command finished with status {status}.",
    )
    error_type = {
        JOB_STATUS_TIMED_OUT: "process_timeout",
        JOB_STATUS_INTERRUPTED: "process_interrupted",
    }.get(status, "process_exit")
    return {
        "type": error_type,
        "message": message[:500],
        "returncode": returncode,
    }


def _discover_result_revisions(job_id: str, topic: object) -> list[str]:
    topic_id = str(topic or "").strip()
    if not topic_id:
        return []
    try:
        root = ensure_within_root(
            OUTPUT_DIR / topic_id / "text_factory" / "artifacts",
            OUTPUT_DIR,
        )
    except (ValueError, ValidationError):
        return []
    if not root.is_dir():
        return []

    revision_ids = []
    for path in root.glob("**/revisions/*/artifact.json"):
        try:
            safe_path = ensure_within_root(path, root)
            payload = json.loads(safe_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, ValidationError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict) or payload.get("generation_run_id") != job_id:
            continue
        revision_id = payload.get("revision_id")
        if isinstance(revision_id, str) and revision_id:
            revision_ids.append(revision_id)
    return sorted(set(revision_ids))


def _retry_payload(
    original: dict[str, Any],
    retried: dict[str, Any],
    stdout: str,
    stderr: str,
) -> dict[str, Any]:
    return {
        "ok": retried["status"] == JOB_STATUS_SUCCEEDED,
        "retry_of": original,
        "retried_job": retried,
        "job_id": retried["id"],
        "command": retried.get("command", ""),
        "returncode": retried.get("returncode"),
        "stdout": stdout,
        "stderr": stderr,
    }


def format_command(command: list[str]) -> str:
    return " ".join(quote(str(part)) for part in command)


def quote(value: str) -> str:
    return f'"{value}"' if " " in value else value


def _operation_from_args(args: list[str]) -> str:
    try:
        tail = cli_command_tail(args)
    except ValidationError:
        return "process"
    return " ".join(tail[:2]) if len(tail) > 1 else tail[0]


def pid_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            return True
        return str(pid) in completed.stdout

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def terminate_pid(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            completed = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return completed.returncode == 0

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return False
    except PermissionError:
        return False
    return True
