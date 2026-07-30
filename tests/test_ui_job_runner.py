import sys
import time

from ui.backend.job_runner import cancel_job, get_job, start_job


def test_job_runner_records_successful_command():
    job = start_job([sys.executable, "-c", "print('job ok')"])

    finished = _wait_for_terminal_job(job.job_id)

    assert finished.status == "succeeded"
    assert finished.returncode == 0
    assert "job ok" in finished.stdout
    assert finished.to_dict()["success"] is True


def test_job_runner_cancels_running_command():
    job = start_job([sys.executable, "-c", "import time; time.sleep(10)"])

    cancelled = cancel_job(job.job_id)
    finished = _wait_for_terminal_job(job.job_id)

    assert cancelled is not None
    assert finished.status == "cancelled"
    assert finished.to_dict()["cancel_requested"] is True


def _wait_for_terminal_job(job_id: str):
    for _ in range(100):
        job = get_job(job_id)
        assert job is not None
        if job.status in {
            "succeeded",
            "failed",
            "cancelled",
            "timed_out",
            "interrupted",
        }:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job did not finish: {job_id}")
