"""Inspect live generation jobs without recovering them or replaying shell commands."""

from collections import deque
import json

from core.application.config.effective_spec_service import effective_project_spec
from core.application.jobs import GenerationJobApplication, GenerationJobService
from core.domain.generation_job import GenerationJobStatus, TERMINAL_JOB_STATUSES
from core.infrastructure.storage.paths import DATA_DIR
from exceptions.validation import ValidationError


def handle_jobs(args) -> int:
    service = GenerationJobService(recover_interrupted=False)
    action = args.jobs_cmd
    code = 0
    if action == "list":
        jobs = service.list_jobs(topic_id=args.topic)
        payload = {"jobs": [job.to_dict() for job in jobs[:args.limit]]}
    elif action == "cancel":
        payload = service.request_cancellation(args.job_id).to_dict()
    else:
        job = service.get_job(args.job_id)
        if action == "status":
            payload = job.to_dict()
        elif action == "logs":
            path = service.store.log_path(job.job_id)
            lines = deque(maxlen=args.tail)
            if args.stream != "stderr" and path.is_file():
                with path.open(encoding="utf-8") as log:
                    lines.extend(line.rstrip() for line in log)
            if args.stream != "stdout" and job.error:
                lines.append(job.error.message)
            payload = {"job_id": job.job_id, "lines": list(lines)}
        else:
            result = _retry(service, job, args.yes)
            payload = result.to_dict()
            if result.status != GenerationJobStatus.SUCCEEDED:
                code = 2
    print(json.dumps(payload, indent=2))
    return code


def _retry(service, job, confirmed):
    if not confirmed or job.status not in TERMINAL_JOB_STATUSES:
        raise ValidationError("Retry requires a terminal job and explicit --yes")
    supported = {
        "regenerate_outline", "generate_scene_plan", "regenerate_scene",
        "regenerate_scene_script", "assemble_final_script", "validate_artifact",
        "fact_check_artifact", "analyze_content_quality",
    }
    if job.operation not in supported:
        raise ValidationError("This operation cannot be retried")
    if job.operation.startswith(("generate_", "regenerate_")) and job.metadata.get("mock") is not True:
        raise ValidationError("Review provider costs and submit a new generation request")
    spec = effective_project_spec(job.topic_id, data_dir=DATA_DIR).to_dict()
    if job.metadata.get("effective_project_spec") != spec:
        raise ValidationError("The project configuration changed. Submit a new request.")
    retry = service.create_job(
        job.topic_id, job.operation, job.target_artifact, target_scene=job.target_scene,
        metadata={**job.metadata, "retry_of": job.job_id},
    )
    return GenerationJobApplication(job_service=service).execute_queued_job(retry.job_id)
