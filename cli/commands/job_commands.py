from __future__ import annotations

import json

from core.application.jobs import GenerationJobService


def handle_jobs(args) -> int:
    service = GenerationJobService()
    if args.jobs_cmd == "list":
        payload = {
            "jobs": [
                job.to_dict()
                for job in service.list_jobs(topic_id=args.topic)
            ]
        }
    elif args.jobs_cmd == "status":
        payload = service.get_job(args.job_id).to_dict()
    else:
        payload = service.request_cancellation(args.job_id).to_dict()
    print(json.dumps(payload, indent=2))
    return 0
