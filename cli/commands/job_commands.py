import json

from core.infrastructure.logging.logger import log
from core.service.job_service import (
    cancel_job,
    format_job_list,
    format_job_logs,
    format_job_retry,
    format_job_status,
    job_logs,
    job_status,
    list_jobs,
    retry_job,
)


def handle_job(args) -> int:
    if args.job_cmd == "list":
        report = list_jobs(limit=args.limit)
        emit(report, args.json, format_job_list(report))
        return 0

    if args.job_cmd == "status":
        report = job_status(args.job_id)
        emit(report, args.json, format_job_status(report))
        return 0

    if args.job_cmd == "logs":
        report = job_logs(
            args.job_id,
            stream=args.stream,
            tail=args.tail,
        )
        emit(report, args.json, format_job_logs(report))
        return 0

    if args.job_cmd == "cancel":
        report = cancel_job(args.job_id)
        emit(report, args.json, format_job_status(report))
        return 0

    if args.job_cmd == "retry":
        report = retry_job(args.job_id, yes=args.yes)
        emit(report, args.json, format_job_retry(report))
        return 0

    log(f"Unknown job command: {args.job_cmd}")
    return 2


def emit(payload: object, json_output: bool, lines: list[str]) -> None:
    if json_output:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    for line in lines:
        log(line)
