from __future__ import annotations

import json

from core.application.jobs import GenerationJobApplication


def handle_regenerate(args) -> int:
    application = GenerationJobApplication()
    common = {
        "prompt_revision_id": args.prompt_revision,
        "mock": args.mock,
        "max_attempts": args.max_attempts,
        "auto_start": False,
    }
    if args.regenerate_kind == "outline":
        job = application.submit_regenerate_outline(
            args.topic,
            **common,
        )
    elif args.regenerate_kind == "scene":
        job = application.submit_regenerate_scene(
            args.topic,
            args.scene,
            **common,
        )
    else:
        job = application.submit_regenerate_scene_script(
            args.topic,
            args.scene,
            **common,
        )
    completed = application.execute_queued_job(job.job_id)
    print(json.dumps(completed.to_dict(), indent=2))
    return 0 if completed.status.value == "SUCCEEDED" else 2


def handle_assemble(args) -> int:
    application = GenerationJobApplication()
    job = application.submit_assembly(
        args.topic,
        max_attempts=args.max_attempts,
        auto_start=False,
    )
    completed = application.execute_queued_job(job.job_id)
    print(json.dumps(completed.to_dict(), indent=2))
    return 0 if completed.status.value == "SUCCEEDED" else 2
