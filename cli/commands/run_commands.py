from core.application.pipeline_operation.cluster_runner import run_cluster
from core.infrastructure.logging.logger import log
from core.pipeline.pipeline import run


def cmd_run_topic(topic: str, mock: bool, fail_fast: bool,
                  product: str,dry_run: bool,resume_from: str | None,) -> int:
    """
    Execute pipeline for a single topic.
    """

    log(f"▶ Running pipeline | topic={topic}")

    pr = run(
        topic=topic,
        mock=mock,
        fail_fast=fail_fast,
        product=product,
        dry_run=dry_run,
        resume_from=resume_from,)

    return 0 if pr.is_success() else 2


def cmd_run_cluster(cluster: str, mock: bool) -> None:
    """
    Execute pipeline for all topics belonging to a cluster.
    """

    log(f"🚀 Running cluster | {cluster}")

    run_cluster(cluster, mock=mock)


def handle_run(args) -> int:

    if args.cluster:
        cmd_run_cluster(args.cluster, args.mock)
        return 0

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
