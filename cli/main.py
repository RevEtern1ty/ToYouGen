from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from core.utils.logger import log
from core.storage.topic_registry import list_topics
from core.orchestration.cluster_runner import run_cluster
from core.storage.topic_initializer import init_topic
from core.service.status_service import get_topic_status
from core.service.queue_service import (add_to_queue,list_queue,pop_next,clear_queue,)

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

def cmd_status(topic: str) -> None:

    try:
        data = get_topic_status(topic)
    except ValueError as e:
        log(str(e))
        return

    log(f"📌 Topic: {data['topic']}")
    log(f"Status: {data['status']}")
    log("")

    log("Steps:")

    for step in data["steps"]:
        name = step["name"]
        status = step["status"]

        if status == "done":
            log(f"✔ {name}")
        elif status == "partial":
            log(f"✖ {name} ({step.get('generated')} / {step.get('total')})")
        else:
            log(f"✖ {name}")

    log("")
    log("Artifacts:")

    expected = [
        "script_path",
        "audio_path",
        "images_dir",
        "video_path",
    ]

    for key in expected:
        if key in data["artifacts"]:
            log(f"  ✔ {key}")
        else:
            log(f"  ✖ {key}")


def main() -> None:

    parser = argparse.ArgumentParser(description="ToYouGen CLI")

    sub = parser.add_subparsers(dest="command")

    # Queue command
    queue_parser = sub.add_parser("queue", help="Manage queue")

    queue_sub = queue_parser.add_subparsers(dest="queue_cmd")

    queue_add = queue_sub.add_parser("add")
    queue_add.add_argument("topic")

    queue_sub.add_parser("list")

    queue_sub.add_parser("run")

    queue_sub.add_parser("clear")

    # Status command
    status_parser = sub.add_parser(
        "status",
        help="Show topic status")

    status_parser.add_argument(
        "topic",
        help="Topic id")

    # List command
    sub.add_parser(
        "list",
        help="List available topics")

    # Init topic

    init_parser = sub.add_parser(
        "init",
        help="Create new topic")

    init_parser.add_argument(
        "topic",
        help="Topic id (folder name)")

    init_parser.add_argument(
        "--title",
        help="Human readable title")

    init_parser.add_argument(
        "--status",
        default="draft",
        help="Topic status")

    init_parser.add_argument(
        "--niche",
        help="Topic niche/category")

    init_parser.add_argument(
        "--cluster",
        help="Cluster id (series grouping)")

    init_parser.add_argument(
        "--episode",
        type=int,
        help="Episode number inside cluster")

    init_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing files")

    # Run command

    run_parser = sub.add_parser(
        "run",
        help="Run pipeline")

    run_parser.add_argument(
        "topic",
        nargs="?",
        help="Topic id")

    run_parser.add_argument(
        "--resume-from",
        help="Resume pipeline from the specified step name",)

    run_parser.add_argument(
        "--cluster",
        help="Run pipeline for entire cluster")

    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show pipeline plan without execution")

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
        help="Pipeline product type")

    args = parser.parse_args()

    try:

        # LIST

        if args.command == "list":
            cmd_list()
            sys.exit(0)

        # STATUS

        if args.command == "status":
            cmd_status(args.topic)
            sys.exit(0)

        # INIT

        if args.command == "init":

            init_topic(
                args.topic,
                title=args.title,
                status=args.status,
                niche=args.niche,
                cluster=args.cluster,
                episode=args.episode,
                overwrite=args.overwrite,)

            sys.exit(0)

        # QUEUE

        if args.command == "queue":

            if args.queue_cmd == "add":
                add_to_queue(args.topic)
                sys.exit(0)

            if args.queue_cmd == "list":
                list_queue()
                sys.exit(0)

            if args.queue_cmd == "clear":
                clear_queue()
                sys.exit(0)

            if args.queue_cmd == "run":
                while True:
                    topic = pop_next()

                    if not topic:
                        log("✅ Queue finished")
                        break

                    log(f"▶ Running from queue: {topic}")

                    pr = run(
                        topic=topic,
                        mock=args.mock if hasattr(args, "mock") else False,
                        fail_fast=True,
                        product="video",
                    )

                    if not pr.is_success():
                        log(f"❌ Failed: {topic}")
                        break

                sys.exit(0)

        # RUN

        if args.command == "run":

            if args.cluster:
                cmd_run_cluster(
                    cluster=args.cluster,
                    mock=args.mock)
                sys.exit(0)

            if not args.topic:
                log("Topic id is required.")
                sys.exit(2)

            code = cmd_run_topic(
                topic=args.topic,
                mock=args.mock,
                fail_fast=args.fail_fast,
                product=args.product,
                dry_run=args.dry_run,
                resume_from=args.resume_from)

            sys.exit(code)

        parser.print_help()

    except ToYouGenError as e:
        log(f"Pipeline failed: {e}")
        sys.exit(getattr(e, "exit_code", 2))

    except Exception as e:
        log(f"Unexpected error: {e}")
        raise


if __name__ == "__main__":
    main()
