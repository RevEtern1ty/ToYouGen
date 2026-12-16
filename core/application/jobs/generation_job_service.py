"""Track job progress, cancellation requests and interrupted work."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactRef
from core.domain.generation_job import (
    TERMINAL_JOB_STATUSES,
    GenerationJob,
    GenerationJobError,
    GenerationJobStatus,
)
from core.infrastructure.storage.generation_job_store import (
    GenerationJobStore,
)
from core.application.jobs.resource_scheduler import (
    ResourceScheduler,
    generation_resource_class,
)
from exceptions.validation import ValidationError


class JobCancelledError(Exception):
    pass


class GenerationJobService:
    def __init__(
        self,
        output_dir: Path | None = None,
        store: GenerationJobStore | None = None,
        *,
        recover_interrupted: bool = True,
    ) -> None:
        self.store = store or GenerationJobStore(output_dir)
        self._lock = threading.RLock()
        if recover_interrupted:
            self.recover_interrupted_jobs()

    def create_job(
        self,
        topic_id: str,
        operation: str,
        target_artifact: ArtifactRef,
        *,
        target_scene: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> GenerationJob:
        topic_id = validate_topic_id(topic_id)
        if not isinstance(operation, str) or not operation:
            raise ValidationError("job operation must be non-empty")
        job_id = f"job_{uuid4().hex}"
        job = GenerationJob(
            job_id=job_id,
            topic_id=topic_id,
            operation=operation,
            target_artifact=target_artifact,
            target_scene=target_scene,
            requested_at=_timestamp(),
            started_at=None,
            completed_at=None,
            status=GenerationJobStatus.QUEUED,
            progress=0,
            current_stage="queued",
            retry_count=0,
            cancellation_requested=False,
            error=None,
            result_revision_ids=(),
            log_reference=f".jobs/logs/{job_id}.log",
            metadata=dict(metadata or {}),
        )
        with self._lock:
            self.store.create(job)
            self._log(job, "Job queued")
        return job

    def get_job(self, job_id: str) -> GenerationJob:
        with self._lock:
            return self.store.load(job_id)

    def list_jobs(
        self,
        *,
        topic_id: str | None = None,
    ) -> list[GenerationJob]:
        with self._lock:
            jobs = self.store.list_jobs()
        if topic_id is None:
            return jobs
        topic_id = validate_topic_id(topic_id)
        return [job for job in jobs if job.topic_id == topic_id]

    def start(self, job_id: str) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.status == GenerationJobStatus.CANCELLED:
                raise JobCancelledError("queued job was cancelled")
            if current.status != GenerationJobStatus.QUEUED:
                raise ValidationError("only queued jobs can start")
            if current.cancellation_requested:
                return self._cancel(current, "Cancelled before start")
            updated = current.evolve(
                status=GenerationJobStatus.RUNNING,
                started_at=_timestamp(),
                current_stage="starting",
                progress=1,
            )
            self.store.save(updated, expected_version=current.version)
            self._log(updated, "Job started")
            return updated

    def checkpoint(
        self,
        job_id: str,
        stage: str,
        progress: int,
    ) -> GenerationJob:
        if not isinstance(stage, str) or not stage:
            raise ValidationError("job stage must be non-empty")
        if (
            isinstance(progress, bool)
            or not isinstance(progress, int)
            or not 0 <= progress <= 100
        ):
            raise ValidationError(
                "job progress must be an integer between 0 and 100"
            )
        with self._lock:
            current = self.store.load(job_id)
            if current.status in {
                GenerationJobStatus.CANCEL_REQUESTED,
                GenerationJobStatus.CANCELLED,
            } or current.cancellation_requested:
                cancelled = self._cancel(
                    current,
                    f"Cancelled before stage: {stage}",
                )
                raise JobCancelledError(cancelled.current_stage)
            if current.status != GenerationJobStatus.RUNNING:
                raise ValidationError("job is not running")
            updated = current.evolve(
                current_stage=stage,
                progress=max(current.progress, progress),
            )
            self.store.save(updated, expected_version=current.version)
            self._log(updated, f"Stage: {stage} ({updated.progress}%)")
            return updated

    def record_revision(
        self,
        job_id: str,
        revision_id: str,
    ) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.status not in {
                GenerationJobStatus.RUNNING,
                GenerationJobStatus.CANCEL_REQUESTED,
            }:
                raise ValidationError(
                    "job revisions can only be recorded while running"
                )
            revisions = list(current.result_revision_ids)
            if revision_id not in revisions:
                revisions.append(revision_id)
            updated = current.evolve(
                result_revision_ids=tuple(revisions)
            )
            self.store.save(updated, expected_version=current.version)
            self._log(updated, f"Revision created: {revision_id}")
            return updated

    def increment_retry(
        self,
        job_id: str,
        error: Exception,
    ) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.cancellation_requested:
                return self._cancel(
                    current,
                    "Cancelled at retry boundary",
                )
            if current.status != GenerationJobStatus.RUNNING:
                raise ValidationError("job is not running")
            updated = current.evolve(
                retry_count=current.retry_count + 1,
                current_stage="retry_wait",
                error=_error_info(error, retryable=True),
            )
            self.store.save(updated, expected_version=current.version)
            self._log(
                updated,
                f"Retry {updated.retry_count}: {type(error).__name__}: "
                f"{error}",
            )
            return updated

    def succeed(
        self,
        job_id: str,
        revision_ids: tuple[str, ...] = (),
    ) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.cancellation_requested:
                return self._cancel(
                    current,
                    "Cancelled after completed stage",
                )
            if current.status != GenerationJobStatus.RUNNING:
                raise ValidationError("only a running job can succeed")
            revisions = tuple(
                dict.fromkeys(
                    [
                        *current.result_revision_ids,
                        *revision_ids,
                    ]
                )
            )
            updated = current.evolve(
                status=GenerationJobStatus.SUCCEEDED,
                completed_at=_timestamp(),
                progress=100,
                current_stage="completed",
                error=None,
                result_revision_ids=revisions,
            )
            self.store.save(updated, expected_version=current.version)
            self._log(updated, "Job succeeded")
            return updated

    def fail(
        self,
        job_id: str,
        error: Exception,
        *,
        retryable: bool,
    ) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.cancellation_requested:
                return self._cancel(
                    current,
                    "Cancelled at failure boundary",
                )
            if current.status != GenerationJobStatus.RUNNING:
                raise ValidationError("only a running job can fail")
            updated = current.evolve(
                status=GenerationJobStatus.FAILED,
                completed_at=_timestamp(),
                current_stage="failed",
                error=_error_info(error, retryable=retryable),
            )
            self.store.save(updated, expected_version=current.version)
            self._log(
                updated,
                f"Job failed: {type(error).__name__}: {error}",
            )
            return updated

    def request_cancellation(self, job_id: str) -> GenerationJob:
        with self._lock:
            current = self.store.load(job_id)
            if current.status in TERMINAL_JOB_STATUSES:
                return current
            if current.status == GenerationJobStatus.QUEUED:
                return self._cancel(
                    current,
                    "Cancelled before start",
                )
            updated = current.evolve(
                status=GenerationJobStatus.CANCEL_REQUESTED,
                cancellation_requested=True,
                current_stage="cancellation_requested",
            )
            self.store.save(updated, expected_version=current.version)
            self._log(updated, "Cancellation requested")
            return updated

    def recover_interrupted_jobs(self) -> list[GenerationJob]:
        recovered: list[GenerationJob] = []
        with self._lock:
            for current in self.store.list_jobs():
                if current.status == GenerationJobStatus.RUNNING:
                    updated = current.evolve(
                        status=GenerationJobStatus.FAILED,
                        completed_at=_timestamp(),
                        current_stage="interrupted",
                        error=GenerationJobError(
                            error_type="InterruptedJob",
                            message=(
                                "Job process ended before completion; "
                                "completed revisions were preserved"
                            ),
                            retryable=True,
                        ),
                    )
                elif current.status == (
                    GenerationJobStatus.CANCEL_REQUESTED
                ):
                    updated = current.evolve(
                        status=GenerationJobStatus.CANCELLED,
                        completed_at=_timestamp(),
                        current_stage="cancelled_after_restart",
                    )
                else:
                    continue
                self.store.save(
                    updated,
                    expected_version=current.version,
                )
                self._log(updated, "Recovered interrupted job")
                recovered.append(updated)
        return recovered

    def _cancel(
        self,
        current: GenerationJob,
        stage: str,
    ) -> GenerationJob:
        if current.status == GenerationJobStatus.CANCELLED:
            return current
        updated = current.evolve(
            status=GenerationJobStatus.CANCELLED,
            completed_at=_timestamp(),
            cancellation_requested=True,
            current_stage=stage,
        )
        self.store.save(updated, expected_version=current.version)
        self._log(updated, stage)
        return updated

    def _log(self, job: GenerationJob, message: str) -> None:
        self.store.append_log(
            job.job_id,
            f"{_timestamp()} {job.status.value} {message}",
        )


class JobOperationControl:
    def __init__(
        self,
        job_id: str,
        service: GenerationJobService,
    ) -> None:
        self.job_id = job_id
        self.service = service

    def checkpoint(self, stage: str, progress: int) -> None:
        self.service.checkpoint(self.job_id, stage, progress)

    def record_revision(self, revision_id: str) -> None:
        self.service.record_revision(self.job_id, revision_id)


class GenerationJobRunner:
    def __init__(
        self,
        service: GenerationJobService,
        *,
        retry_delay: Callable[[int], None] | None = None,
        scheduler: ResourceScheduler | None = None,
    ) -> None:
        self.service = service
        self.retry_delay = retry_delay or (lambda retry_count: None)
        self.scheduler = scheduler or ResourceScheduler()
        self._futures: dict[str, Future[Any]] = {}

    def execute(
        self,
        job_id: str,
        operation: Callable[[JobOperationControl], Any],
        *,
        max_attempts: int = 1,
    ) -> GenerationJob:
        if max_attempts < 1:
            raise ValidationError("max_attempts must be at least 1")
        try:
            self.service.start(job_id)
        except JobCancelledError:
            return self.service.get_job(job_id)
        control = JobOperationControl(job_id, self.service)
        for attempt in range(1, max_attempts + 1):
            try:
                control.checkpoint("attempt", 2)
                result = operation(control)
                revision_ids = tuple(
                    getattr(result, "revision_ids", ())
                )
                return self.service.succeed(job_id, revision_ids)
            except JobCancelledError:
                return self.service.get_job(job_id)
            except Exception as exc:
                retryable = _is_retryable(exc)
                if retryable and attempt < max_attempts:
                    self.service.increment_retry(job_id, exc)
                    try:
                        control.checkpoint("retry_boundary", 2)
                    except JobCancelledError:
                        return self.service.get_job(job_id)
                    self.retry_delay(attempt)
                    continue
                return self.service.fail(
                    job_id,
                    exc,
                    retryable=retryable,
                )
        raise RuntimeError("job runner exhausted without terminal state")

    def submit(
        self,
        job: GenerationJob,
        operation: Callable[[JobOperationControl], Any],
        *,
        max_attempts: int = 1,
    ) -> GenerationJob:
        try:
            future = self.scheduler.submit(
                job.job_id,
                generation_resource_class(job.operation),
                lambda: self.execute(
                    job.job_id,
                    operation,
                    max_attempts=max_attempts,
                ),
            )
        except Exception as exc:
            self.service.start(job.job_id)
            self.service.fail(job.job_id, exc, retryable=True)
            raise
        self._futures[job.job_id] = future
        return job


def _is_retryable(error: Exception) -> bool:
    return not isinstance(error, (ValidationError, JobCancelledError))


def _error_info(
    error: Exception,
    *,
    retryable: bool,
) -> GenerationJobError:
    message = str(error).strip() or type(error).__name__
    return GenerationJobError(
        error_type=type(error).__name__,
        message=message[:2000],
        retryable=retryable,
    )


def _timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )
