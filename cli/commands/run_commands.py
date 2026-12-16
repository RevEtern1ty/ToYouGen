"""Preview or execute a bounded pipeline run for a topic or cluster."""

from core.application.pipeline_operation.cluster_runner import run_cluster
from core.infrastructure.logging.logger import log
from core.pipeline.pipeline import run
from core.service.run_plan_service import build_run_plan, format_run_plan


def cmd_run_topic(
    topic: str,
    mock: bool,
    fail_fast: bool | None,
    product: str,
    dry_run: bool,
    resume_from: str | None,
    until_step: str | None,
) -> int:
    """
    Execute pipeline for a single topic.
    """

    log(f"[RUN] Running pipeline | topic={topic}")

    pr = run(
        topic=topic,
        mock=mock,
        fail_fast=fail_fast,
        product=product,
        dry_run=dry_run,
        resume_from=resume_from,
        until_step=until_step,
    )

    return 0 if pr.is_success() else 2


def cmd_run_cluster(
    cluster: str,
    mock: bool,
    product: str,
    *,
    fail_fast: bool | None,
    dry_run: bool,
    resume_from: str | None,
    until_step: str | None = None,
) -> int:
    """
    Execute pipeline for all topics belonging to a cluster.
    """

    log(f"[RUN] Running cluster | {cluster}")

    result = run_cluster(
        cluster,
        mock=mock,
        product=product,
        fail_fast=fail_fast,
        dry_run=dry_run,
        resume_from=resume_from,
        until_step=until_step,
    )
    failed = [item.topic for item in result.topics if not item.success]
    if failed:
        log(f"Cluster failed topics: {', '.join(failed)}")
    return 0 if result.is_success() else 2


def handle_run(args) -> int:

    plan = getattr(args, "plan", False)
    cluster = getattr(args, "cluster", None)
    topic = getattr(args, "topic", None)
    until_step = getattr(args, "until_step", None)

    if plan:
        if cluster:
            log("Run planning is supported for a single topic. Use a topic, not --cluster.")
            return 2
        if not topic:
            log("Topic id is required.")
            return 2
        plan = build_run_plan(
            topic=topic,
            mock=args.mock,
            fail_fast=args.fail_fast,
            product=args.product,
            resume_from=args.resume_from,
            until_step=until_step,
        )
        for line in format_run_plan(plan):
            log(line)
        has_blocked_steps = any(
            step["action"] == "blocked" for step in plan["steps"]
        )
        return 2 if has_blocked_steps else 0

    if cluster:
        if topic:
            log("Use either a topic or --cluster, not both.")
            return 2
        return cmd_run_cluster(
            cluster,
            args.mock,
            args.product,
            fail_fast=args.fail_fast,
            dry_run=args.dry_run,
            resume_from=args.resume_from,
            until_step=until_step,
        )

    if not topic:
        log("Topic id is required.")
        return 2

    return cmd_run_topic(
        topic=topic,
        mock=args.mock,
        fail_fast=args.fail_fast,
        product=args.product,
        dry_run=args.dry_run,
        resume_from=args.resume_from,
        until_step=until_step,
    )
