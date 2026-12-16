"""Translate generation requests into executable jobs and capture their results."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from core.application.config.effective_spec_service import effective_project_spec
from core.application.generation import SelectiveRegenerationService
from core.application.jobs.generation_job_service import (
    GenerationJobRunner,
    GenerationJobService,
    JobOperationControl,
)
from core.application.jobs.resource_scheduler import ResourceScheduler
from core.application.quality import QualityActionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.generation_job import GenerationJob
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR


class GenerationJobApplication:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        job_service: GenerationJobService | None = None,
        runner: GenerationJobRunner | None = None,
        regeneration_service: SelectiveRegenerationService | None = None,
        quality_service: QualityActionService | None = None,
        scheduler: ResourceScheduler | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.job_service = job_service or GenerationJobService(
            self.output_dir
        )
        self.runner = runner or GenerationJobRunner(
            self.job_service,
            scheduler=scheduler,
        )
        self.regeneration = (
            regeneration_service
            or SelectiveRegenerationService(
                data_dir=self.data_dir,
                output_dir=self.output_dir,
            )
        )
        self.quality = quality_service or QualityActionService(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
        )

    def submit_regenerate_outline(
        self,
        topic_id: str,
        *,
        prompt_revision_id: str | None = None,
        mock: bool = False,
        max_attempts: int = 1,
        auto_start: bool = True,
    ) -> GenerationJob:
        target = ArtifactRef(ArtifactKind.OUTLINE)
        return self._submit(
            topic_id,
            "regenerate_outline",
            target,
            lambda control: self.regeneration.regenerate_outline(
                topic_id,
                prompt_revision_id,
                mock=mock,
                generation_run_id=control.job_id,
                control=control,
            ),
            metadata={
                "prompt_revision_id": prompt_revision_id,
                "mock": mock,
                "max_attempts": max_attempts,
            },
            max_attempts=max_attempts,
            auto_start=auto_start,
        )

    def submit_regenerate_scene(
        self,
        topic_id: str,
        scene_id: str,
        *,
        prompt_revision_id: str | None = None,
        mock: bool = False,
        max_attempts: int = 1,
        auto_start: bool = True,
    ) -> GenerationJob:
        target = ArtifactRef(ArtifactKind.SCENE, scene_id)
        return self._submit(
            topic_id,
            "regenerate_scene",
            target,
            lambda control: self.regeneration.regenerate_scene(
                topic_id,
                scene_id,
                prompt_revision_id,
                mock=mock,
                generation_run_id=control.job_id,
                control=control,
            ),
            target_scene=scene_id,
            metadata={
                "prompt_revision_id": prompt_revision_id,
                "mock": mock,
                "max_attempts": max_attempts,
            },
            max_attempts=max_attempts,
            auto_start=auto_start,
        )

    def submit_generate_scene_plan(
        self,
        topic_id: str,
        *,
        prompt_revision_id: str | None = None,
        mock: bool = False,
        max_attempts: int = 1,
        auto_start: bool = True,
    ) -> GenerationJob:
        target = ArtifactRef(ArtifactKind.SCENE_PLAN)
        return self._submit(
            topic_id,
            "generate_scene_plan",
            target,
            lambda control: self.regeneration.generate_scene_plan(
                topic_id,
                prompt_revision_id,
                mock=mock,
                generation_run_id=control.job_id,
                control=control,
            ),
            metadata={
                "prompt_revision_id": prompt_revision_id,
                "mock": mock,
                "max_attempts": max_attempts,
            },
            max_attempts=max_attempts,
            auto_start=auto_start,
        )

    def submit_regenerate_scene_script(
        self,
        topic_id: str,
        scene_id: str,
        *,
        prompt_revision_id: str | None = None,
        mock: bool = False,
        max_attempts: int = 1,
        auto_start: bool = True,
    ) -> GenerationJob:
        target = ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id)
        return self._submit(
            topic_id,
            "regenerate_scene_script",
            target,
            lambda control: self.regeneration.regenerate_scene_script(
                topic_id,
                scene_id,
                prompt_revision_id,
                mock=mock,
                generation_run_id=control.job_id,
                control=control,
            ),
            target_scene=scene_id,
            metadata={
                "prompt_revision_id": prompt_revision_id,
                "mock": mock,
                "max_attempts": max_attempts,
            },
            max_attempts=max_attempts,
            auto_start=auto_start,
        )

    def submit_assembly(
        self,
        topic_id: str,
        *,
        max_attempts: int = 1,
        auto_start: bool = True,
    ) -> GenerationJob:
        target = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        return self._submit(
            topic_id,
            "assemble_final_script",
            target,
            lambda control: self.regeneration.assemble_final_script(
                topic_id,
                generation_run_id=control.job_id,
                control=control,
            ),
            metadata={"max_attempts": max_attempts},
            max_attempts=max_attempts,
            auto_start=auto_start,
        )

    def submit_validation(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        auto_start: bool = True,
    ) -> GenerationJob:
        return self._submit(
            topic_id,
            "validate_artifact",
            artifact_ref,
            lambda control: _quality_operation(
                control,
                lambda: self.quality.validate_artifact(
                    topic_id,
                    artifact_ref,
                    revision_id,
                ),
            ),
            target_scene=artifact_ref.item_id,
            metadata={"revision_id": revision_id, "max_attempts": 1},
            max_attempts=1,
            auto_start=auto_start,
        )

    def submit_fact_check(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        auto_start: bool = True,
    ) -> GenerationJob:
        return self._submit(
            topic_id,
            "fact_check_artifact",
            artifact_ref,
            lambda control: _quality_operation(
                control,
                lambda: self.quality.fact_check_artifact(
                    topic_id,
                    artifact_ref,
                    revision_id,
                ),
            ),
            target_scene=artifact_ref.item_id,
            metadata={"revision_id": revision_id, "max_attempts": 1},
            max_attempts=1,
            auto_start=auto_start,
        )

    def submit_content_quality(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        auto_start: bool = True,
    ) -> GenerationJob:
        return self._submit(
            topic_id,
            "analyze_content_quality",
            artifact_ref,
            lambda control: _quality_operation(
                control,
                lambda: self.quality.analyze_content_quality(
                    topic_id,
                    artifact_ref,
                    revision_id,
                ),
            ),
            target_scene=artifact_ref.item_id,
            metadata={"revision_id": revision_id, "max_attempts": 1},
            max_attempts=1,
            auto_start=auto_start,
        )

    def execute_queued_job(self, job_id: str) -> GenerationJob:
        job = self.job_service.get_job(job_id)
        metadata = job.metadata
        max_attempts = metadata.get("max_attempts", 1)
        if not isinstance(max_attempts, int):
            max_attempts = 1
        operation: Callable[[JobOperationControl], Any]
        if job.operation == "regenerate_outline":
            operation = lambda control: (
                self.regeneration.regenerate_outline(
                    job.topic_id,
                    _optional_metadata_string(
                        metadata,
                        "prompt_revision_id",
                    ),
                    mock=bool(metadata.get("mock", False)),
                    generation_run_id=job.job_id,
                    control=control,
                )
            )
        elif job.operation == "generate_scene_plan":
            operation = lambda control: (
                self.regeneration.generate_scene_plan(
                    job.topic_id,
                    _optional_metadata_string(
                        metadata,
                        "prompt_revision_id",
                    ),
                    mock=bool(metadata.get("mock", False)),
                    generation_run_id=job.job_id,
                    control=control,
                )
            )
        elif job.operation == "regenerate_scene":
            operation = lambda control: (
                self.regeneration.regenerate_scene(
                    job.topic_id,
                    job.target_scene or "",
                    _optional_metadata_string(
                        metadata,
                        "prompt_revision_id",
                    ),
                    mock=bool(metadata.get("mock", False)),
                    generation_run_id=job.job_id,
                    control=control,
                )
            )
        elif job.operation == "regenerate_scene_script":
            operation = lambda control: (
                self.regeneration.regenerate_scene_script(
                    job.topic_id,
                    job.target_scene or "",
                    _optional_metadata_string(
                        metadata,
                        "prompt_revision_id",
                    ),
                    mock=bool(metadata.get("mock", False)),
                    generation_run_id=job.job_id,
                    control=control,
                )
            )
        elif job.operation == "assemble_final_script":
            operation = lambda control: (
                self.regeneration.assemble_final_script(
                    job.topic_id,
                    generation_run_id=job.job_id,
                    control=control,
                )
            )
        elif job.operation == "validate_artifact":
            operation = lambda control: _quality_operation(
                control,
                lambda: self.quality.validate_artifact(
                    job.topic_id,
                    job.target_artifact,
                    _required_metadata_string(
                        metadata,
                        "revision_id",
                    ),
                ),
            )
        elif job.operation == "fact_check_artifact":
            operation = lambda control: _quality_operation(
                control,
                lambda: self.quality.fact_check_artifact(
                    job.topic_id,
                    job.target_artifact,
                    _required_metadata_string(
                        metadata,
                        "revision_id",
                    ),
                ),
            )
        elif job.operation == "analyze_content_quality":
            operation = lambda control: _quality_operation(
                control,
                lambda: self.quality.analyze_content_quality(
                    job.topic_id,
                    job.target_artifact,
                    _required_metadata_string(
                        metadata,
                        "revision_id",
                    ),
                ),
            )
        else:
            raise ValueError(f"unsupported job operation: {job.operation}")
        return self.runner.execute(
            job.job_id,
            operation,
            max_attempts=max_attempts,
        )

    def scheduler_snapshot(self) -> dict[str, Any]:
        return self.runner.scheduler.snapshot()

    def _submit(
        self,
        topic_id: str,
        operation: str,
        target: ArtifactRef,
        callback: Callable[[JobOperationControl], Any],
        *,
        target_scene: str | None = None,
        metadata: dict[str, Any],
        max_attempts: int,
        auto_start: bool,
    ) -> GenerationJob:
        effective_spec = effective_project_spec(
            topic_id,
            data_dir=self.data_dir,
        )
        job = self.job_service.create_job(
            topic_id,
            operation,
            target,
            target_scene=target_scene,
            metadata={
                **metadata,
                "effective_project_spec": effective_spec.to_dict(),
            },
        )
        if auto_start:
            self.runner.submit(
                job,
                callback,
                max_attempts=max_attempts,
            )
        return job


def _quality_operation(
    control: JobOperationControl,
    operation: Callable[[], Any],
) -> Any:
    control.checkpoint("load_revision", 10)
    control.checkpoint("quality_analysis", 30)
    report = operation()
    control.checkpoint("persist_report", 90)
    return report


def _optional_metadata_string(
    metadata: dict[str, Any],
    field: str,
) -> str | None:
    value = metadata.get(field)
    return value if isinstance(value, str) and value else None


def _required_metadata_string(
    metadata: dict[str, Any],
    field: str,
) -> str:
    value = _optional_metadata_string(metadata, field)
    if value is None:
        raise ValueError(f"job metadata is missing {field}")
    return value
