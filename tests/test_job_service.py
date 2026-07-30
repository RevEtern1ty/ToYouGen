import json

from core.service import job_service
from exceptions.validation import ValidationError


class FakeProcess:
    pid = 321
    returncode = 0

    def communicate(self, timeout=None):
        return "retried\n", ""


def test_job_service_records_finished_job(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")

    job = job_service.start_job(
        ["python", "-m", "cli.main", "list"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.attach_job_pid(job["id"], 123)
    finished = job_service.finish_job(
        job["id"],
        returncode=0,
        stdout="hello\n",
        stderr="",
        duration_sec=0.25,
    )

    assert finished["status"] == "succeeded"
    assert finished["returncode"] == 0
    assert job_service.job_status(job["id"])["status"] == "succeeded"

    logs = job_service.job_logs(job["id"])
    assert logs["stdout"] == "hello\n"
    assert logs["stderr"] == ""

    listing = job_service.list_jobs()
    assert listing["count"] == 1
    assert listing["jobs"][0]["id"] == job["id"]


def test_job_record_exposes_persistent_lifecycle_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")

    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
        topic="demo",
        target="outline",
    )

    assert job["status"] == "queued"
    assert job["requested_at"] == job["created_at"]
    assert job["started_at"] is None
    assert job["target"] == "outline"
    assert job["retry_count"] == 0
    assert job["current_stage"] == "queued"
    assert job["result_revisions"] == []
    assert job["error"] is None
    assert job["log_reference"] == {
        "stdout": "stdout.txt",
        "stderr": "stderr.txt",
    }

    running = job_service.attach_job_pid(job["id"], 123)

    assert running["status"] == "running"
    assert running["started_at"]
    assert running["current_stage"] == "running"


def test_job_progress_and_streamed_logs_persist_across_service_reads(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
        topic="demo",
    )

    progress = job_service.update_job_progress(
        job["id"],
        current=2,
        total=5,
        message="Generating scenes",
    )
    job_service.append_job_log(job["id"], "scene 1 complete\n")

    assert progress["progress"]["percent"] == 40
    assert job_service.read_job_record(job["id"])["topic"] == "demo"
    assert "scene 1 complete" in job_service.job_logs(job["id"])["stdout"]


def test_restart_reconciliation_marks_dead_running_job_interrupted(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(job_service, "pid_is_running", lambda _pid: False)
    job = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.attach_job_pid(job["id"], 456)

    interrupted = job_service.mark_interrupted_jobs()

    assert interrupted[0]["status"] == "interrupted"
    assert interrupted[0]["error"]["type"] == "process_interrupted"
    assert job_service.job_status(job["id"])["status"] == "interrupted"


def test_restart_reconciliation_marks_unstarted_job_interrupted(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    job = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )

    interrupted = job_service.mark_interrupted_jobs()

    assert interrupted[0]["id"] == job["id"]
    assert interrupted[0]["status"] == "interrupted"
    assert interrupted[0]["completed_at"]


def test_legacy_lost_status_is_reported_as_interrupted(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    job = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    record = job_service.read_job_record(job["id"])
    record["status"] = "lost"
    job_service.write_job_record(record)

    loaded = job_service.job_status(job["id"])

    assert loaded["status"] == "interrupted"


def test_job_cancel_for_terminal_job_is_non_destructive(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")

    job = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.finish_job(
        job["id"],
        returncode=2,
        stdout="",
        stderr="missing dependency",
        duration_sec=0.1,
    )

    cancelled = job_service.cancel_job(job["id"])

    assert cancelled["status"] == "failed"
    assert "already failed" in cancelled["cancel_message"]


def test_cancel_requested_job_becomes_cancelled_when_pid_exits(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(job_service, "pid_is_running", lambda pid: False)
    monkeypatch.setattr(job_service, "terminate_pid", lambda pid: True)

    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.attach_job_pid(job["id"], 123)
    requested = job_service.cancel_job(job["id"])
    refreshed = job_service.refresh_job_status(job["id"])

    assert requested["status"] == "cancel_requested"
    assert refreshed["status"] == "cancelled"


def test_cancel_request_is_persisted_before_process_termination(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.attach_job_pid(job["id"], 123)

    def assert_cancel_persisted(_pid):
        persisted = job_service.read_job_record(job["id"])
        assert persisted["status"] == "cancel_requested"
        assert persisted["cancel_requested_at"]
        return True

    monkeypatch.setattr(job_service, "terminate_pid", assert_cancel_persisted)

    job_service.cancel_job(job["id"])


def test_retry_job_runs_terminal_read_only_command_as_new_job(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(job_service, "BASE_DIR", tmp_path)
    monkeypatch.setattr(job_service.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())

    job = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.finish_job(
        job["id"],
        returncode=1,
        stdout="",
        stderr="failed once",
        duration_sec=0.1,
    )

    report = job_service.retry_job(job["id"])

    assert report["retry_of"]["id"] == job["id"]
    assert report["retried_job"]["id"] != job["id"]
    assert report["retried_job"]["status"] == "succeeded"
    assert report["retried_job"]["retry_of"] == job["id"]
    assert report["retried_job"]["attempt"] == 2
    assert report["retried_job"]["retry_count"] == 1
    assert report["stdout"] == "retried\n"
    assert job_service.job_logs(report["retried_job"]["id"])["stdout"] == "retried\n"


def test_failed_job_records_structured_error_and_result_revisions(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
        topic="demo",
    )

    failed = job_service.finish_job(
        job["id"],
        returncode=3,
        stdout="",
        stderr="Provider unavailable\ntrace details",
        duration_sec=0.1,
        result_revisions=["rev-partial"],
    )

    assert failed["status"] == "failed"
    assert failed["completed_at"]
    assert failed["current_stage"] == "failed"
    assert failed["result_revisions"] == ["rev-partial"]
    assert failed["error"] == {
        "type": "process_exit",
        "message": "Provider unavailable",
        "returncode": 3,
    }


def test_finished_job_discovers_revisions_linked_by_generation_run_id(
    tmp_path,
    monkeypatch,
):
    jobs_dir = tmp_path / "output" / ".jobs"
    output_dir = tmp_path / "output"
    monkeypatch.setattr(job_service, "JOBS_DIR", jobs_dir)
    monkeypatch.setattr(job_service, "OUTPUT_DIR", output_dir)
    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
        topic="demo",
    )
    artifact_path = (
        output_dir
        / "demo"
        / "text_factory"
        / "artifacts"
        / "outline"
        / "revisions"
        / "rev-linked"
        / "artifact.json"
    )
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_text(
        json.dumps(
            {
                "revision_id": "rev-linked",
                "generation_run_id": job["id"],
            }
        ),
        encoding="utf-8",
    )

    finished = job_service.finish_job(
        job["id"],
        returncode=0,
        stdout="",
        stderr="",
        duration_sec=0.1,
    )

    assert finished["result_revisions"] == ["rev-linked"]


def test_retry_job_requires_confirmation_for_mutating_commands(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(job_service, "BASE_DIR", tmp_path)

    job = job_service.start_job(
        ["python", "-m", "cli.main", "run", "demo", "--mock"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.finish_job(
        job["id"],
        returncode=1,
        stdout="",
        stderr="failed once",
        duration_sec=0.1,
    )

    try:
        job_service.retry_job(job["id"])
    except ValidationError as exc:
        assert "may modify files" in str(exc)
    else:
        raise AssertionError("Expected mutating retry to require confirmation")


def test_retry_job_refuses_delete_even_with_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(job_service, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(job_service, "BASE_DIR", tmp_path)

    job = job_service.start_job(
        ["python", "-m", "cli.main", "delete", "topic", "demo", "--yes"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
    )
    job_service.finish_job(
        job["id"],
        returncode=1,
        stdout="",
        stderr="failed once",
        duration_sec=0.1,
    )

    try:
        job_service.retry_job(job["id"], yes=True)
    except ValidationError as exc:
        assert "Refusing to retry destructive command" in str(exc)
    else:
        raise AssertionError("Expected destructive retry to be refused")
