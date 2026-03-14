from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from core.utils.logger import log
from core.storage.topic_registry import list_topics
from core.orchestration.cluster_runner import run_cluster

import sys
import argparse

def cmd_list() -> None:
    """
    List all topics stored in the topic registry.
    """

    topics = list_topics()

    if not topics:
        log("No topics found.")
        return

    log("Available topics:")

    for topic_id, entry in topics.items():
        log(
            f"- {topic_id:<15} "
            f"[{entry.status:<10}] "
            f"{entry.title}")


def cmd_run_topic(topic: str, mock: bool, fail_fast: bool, product: str) -> int:
    """
    Execute pipeline for a single topic.
    """

    log(f"▶ Running pipeline | topic={topic}")

    pr = run(
        topic=topic,
        mock=mock,
        fail_fast=fail_fast,
        product=product,)

    return 0 if pr.is_success() else 2

def cmd_run_cluster(cluster: str, mock: bool) -> None:
    """
    Execute pipeline for all topics belonging to a cluster.
    """

    log(f"🚀 Running cluster | {cluster}")

    run_cluster(cluster, mock=mock)


def main() -> None:

    parser = argparse.ArgumentParser(description="ToYouGen CLI")

    sub = parser.add_subparsers(dest="command")

    # List command
    sub.add_parser(
        "list",
        help="List available topics")

    # Run command

    run_parser = sub.add_parser(
        "run",
        help="Run pipeline")

    run_parser.add_argument(
        "topic",
        nargs="?",
        help="Topic id")

    run_parser.add_argument(
        "--cluster",
        help="Run pipeline for entire cluster")

    run_parser.add_argument(
        "--mock",
        action="store_true",
        help="Run pipeline in mock mode")

    run_parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop pipeline on first error")
    run_parser.add_argument(
        "--product",
        default="video",
        choices=["video", "etsy", "all"],
        help="Pipeline product type",)

    args = parser.parse_args()

    try:

        # LIST

        if args.command == "list":
            cmd_list()
            sys.exit(0)

        # RUN

        if args.command == "run":

            # Cluster execution
            if args.cluster:
                cmd_run_cluster(
                    cluster=args.cluster,
                    mock=args.mock,
                )
                sys.exit(0)

            # Topic execution
            if not args.topic:
                log("Topic id is required.")
                sys.exit(2)

            code = cmd_run_topic(
                topic=args.topic,
                mock=args.mock,
                fail_fast=args.fail_fast,
                product=args.product)

            sys.exit(code)

        # --------------------------------

        parser.print_help()

    except ToYouGenError as e:
        log(f"Pipeline failed: {e}")
        sys.exit(getattr(e, "exit_code", 2))

    except Exception as e:
        log(f"Unexpected error: {e}")
        raise


if __name__ == "__main__":
    main()
