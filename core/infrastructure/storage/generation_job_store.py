"""Save and retrieve job state across worker and server restarts."""

from __future__ import annotations

from pathlib import Path

from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.generation_job import GenerationJob
from core.infrastructure.storage.artifact_paths import validate_storage_id
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.logging.logger import redact_sensitive_text
from core.production.content.text_generation.io import read_json


class GenerationJobStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.root = ensure_within_root(
            self.output_dir / ".jobs",
            self.output_dir,
        )

    def create(self, job: GenerationJob) -> Path:
        path = self.job_path(job.job_id)
        if path.exists():
            raise FileExistsError(
                f"generation job already exists: {job.job_id}"
            )
        return atomic_write_json(path, job.to_dict())

    def save(
        self,
        job: GenerationJob,
        *,
        expected_version: int,
    ) -> Path:
        current = self.load(job.job_id)
        if current.version != expected_version:
            raise ArtifactConflictError(
                "generation job changed concurrently"
            )
        if job.version != expected_version + 1:
            raise ArtifactConflictError(
                "generation job version must advance by one"
            )
        return atomic_write_json(
            self.job_path(job.job_id),
            job.to_dict(),
        )

    def load(self, job_id: str) -> GenerationJob:
        path = self.job_path(job_id)
        if not path.is_file():
            raise FileNotFoundError(
                f"generation job not found: {job_id}"
            )
        return GenerationJob.from_dict(read_json(path))

    def list_jobs(self) -> list[GenerationJob]:
        if not self.root.exists():
            return []
        jobs = [
            GenerationJob.from_dict(read_json(path))
            for path in self.root.glob("*.json")
            if path.is_file()
        ]
        return sorted(
            jobs,
            key=lambda job: (job.requested_at, job.job_id),
            reverse=True,
        )

    def append_log(self, job_id: str, line: str) -> Path:
        path = self.log_path(job_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(redact_sensitive_text(line).rstrip() + "\n")
        return path

    def job_path(self, job_id: str) -> Path:
        validate_storage_id(job_id, "job_id")
        return ensure_within_root(
            self.root / f"{job_id}.json",
            self.root,
        )

    def log_path(self, job_id: str) -> Path:
        validate_storage_id(job_id, "job_id")
        return ensure_within_root(
            self.root / "logs" / f"{job_id}.log",
            self.root,
        )
