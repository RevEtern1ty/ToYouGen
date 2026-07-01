from core.application.pipeline_operation.cluster_runner import run_cluster
from core.infrastructure.logging.logger import log
from core.pipeline.pipeline import run


def cmd_run_topic(
    topic: str,
    mock: bool,
    fail_fast: bool | None,
    product: str,
    dry_run: bool,
    resume_from: str | None,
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
        resume_from=resume_from,)

    return 0 if pr.is_success() else 2


def cmd_run_cluster(
    cluster: str,
    mock: bool,
    product: str,
    *,
    fail_fast: bool | None,
    dry_run: bool,
    resume_from: str | None,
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
    )
    failed = [item.topic for item in result.topics if not item.success]
    if failed:
        log(f"Cluster failed topics: {', '.join(failed)}")
    return 0 if result.is_success() else 2


def handle_run(args) -> int:

    if args.cluster:
        if args.topic:
            log("Use either a topic or --cluster, not both.")
            return 2
        return cmd_run_cluster(
            args.cluster,
            args.mock,
            args.product,
            fail_fast=args.fail_fast,
            dry_run=args.dry_run,
            resume_from=args.resume_from,
        )

    if not args.topic:
        log("Topic id is required.")
        return 2

    return cmd_run_topic(
        topic=args.topic,
        mock=args.mock,
        fail_fast=args.fail_fast,
        product=args.product,
        dry_run=args.dry_run,
        resume_from=args.resume_from,)
