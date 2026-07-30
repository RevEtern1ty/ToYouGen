from __future__ import annotations

import json

from core.application.jobs import GenerationJobApplication
from core.application.workspace.artifact_editor import artifact_ref_from_api


def handle_validate_artifact(args) -> int:
    application = GenerationJobApplication()
    artifact_ref = artifact_ref_from_api(
        args.artifact_kind,
        args.artifact_id,
    )
    job = application.submit_validation(
        args.topic,
        artifact_ref,
        args.revision,
        auto_start=False,
    )
    completed = application.execute_queued_job(job.job_id)
    print(json.dumps(completed.to_dict(), indent=2))
    return 0 if completed.status.value == "SUCCEEDED" else 2


def handle_fact_check_artifact(args) -> int:
    application = GenerationJobApplication()
    artifact_ref = artifact_ref_from_api(
        args.artifact_kind,
        args.artifact_id,
    )
    job = application.submit_fact_check(
        args.topic,
        artifact_ref,
        args.revision,
        auto_start=False,
    )
    completed = application.execute_queued_job(job.job_id)
    print(json.dumps(completed.to_dict(), indent=2))
    return 0 if completed.status.value == "SUCCEEDED" else 2
