from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import list_topics
from core.application.pipeline_operation.cluster_runner import run_cluster
from core.application.topic.topic_initializer import init_topic
from core.service.status_service import get_topic_status
from core.service.queue_service import (add_to_queue,list_queue,pop_next,clear_queue,)
from core.application.pipeline_operation.health_pipeline import print_health
from core.application.topic.delete_topic import delete_topic
from core.application.delete import (delete_artifact,delete_locks,delete_pipeline_result,delete_step_artifacts,delete_topic_data,delete_topic_full,delete_topic_output,)
from core.service.inspect_service import inspect_topic
from core.application.pipeline_operation.clean_pipeline import clean_topic_output, clean_step_output
from core.application.pipeline_operation.update_pipeline import update_topic,update_artifact
from core.application.topic.lock_topic import (lock_topic_step,unlock_topic_step,lock_topic_artifact,unlock_topic_artifact,get_topic_locks,)
from core.pipeline.artifacts import EXPECTED_ARTIFACTS
from core.service.config_service import get_effective_config, flatten_config

import sys
import argparse
import traceback

def cmd_config(topic: str) -> None:
    """
    Show effective generation config for a topic.
    """

    try:
        config = get_effective_config(topic)
    except ValueError as e:
        log(str(e))
        return

    log(f"⚙ Effective config for topic: {topic}")
    log("")

    for key, value in flatten_config(config):
        log(f"{key:<35} = {value}")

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

    for key in EXPECTED_ARTIFACTS:
        if key in data["artifacts"]:
            log(f"  ✔ {key}")
        else:
            log(f"  ✖ {key}")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        return handle_command(args)

    except ToYouGenError as e:
        log(f"Pipeline failed: {e}")
        return getattr(e, "exit_code", 2)

    except Exception as e:
        log(f"Unexpected error: {e}")
        traceback.print_exc()
        raise

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ToYouGen CLI")

    sub = parser.add_subparsers(dest="command")

    # LOCK
    lock_parser = sub.add_parser("lock", help="Lock step or artifact")
    lock_parser.add_argument("topic")
    lock_parser.add_argument("--step")
    lock_parser.add_argument("--artifact")

    # UNLOCK
    unlock_parser = sub.add_parser("unlock", help="Unlock step or artifact")
    unlock_parser.add_argument("topic")
    unlock_parser.add_argument("--step")
    unlock_parser.add_argument("--artifact")

    # LOCKS LIST
    locks_parser = sub.add_parser("locks", help="Show locks for topic")
    locks_parser.add_argument("topic")

    # UPDATE
    update_parser = sub.add_parser(
        "update",
        help="Rebuild specific step and dependent outputs")

    update_parser.add_argument("topic")
    update_parser.add_argument("--step", required=True)

    update_parser.add_argument("--mock", action="store_true")
    update_parser.add_argument("--fail-fast", action="store_true")

    update_file_parser = sub.add_parser(
        "update-file",
        help="Update a single artifact and rebuild dependent steps")

    update_file_parser.add_argument("topic", type=str)
    update_file_parser.add_argument("--file", required=True, help="Artifact name (e.g. script.txt)")
    update_file_parser.add_argument("--mock", action="store_true")

    # CLEAN
    clean_parser = sub.add_parser("clean", help="Clean topic output or step artifacts")
    clean_parser.add_argument("topic", help="Topic id")

    clean_group = clean_parser.add_mutually_exclusive_group(required=True)
    clean_group.add_argument(
        "--step",
        help="Clean only artifacts produced by a specific step",)
    clean_group.add_argument(
        "--all",
        action="store_true",
        help="Clean full output directory for topic",)

    # INSPECT
    inspect_parser = sub.add_parser("inspect", help="Inspect topic before run")
    inspect_parser.add_argument("topic")

    # QUEUE
    queue_parser = sub.add_parser("queue", help="Manage queue")
    queue_sub = queue_parser.add_subparsers(dest="queue_cmd")

    queue_add = queue_sub.add_parser("add")
    queue_add.add_argument("topic")

    queue_sub.add_parser("list")
    queue_sub.add_parser("run")
    queue_sub.add_parser("clear")

    # HEALTH
    health_parser = sub.add_parser("health", help="Check topic health")
    health_parser.add_argument("topic")

    # DELETE
    delete_parser = sub.add_parser("delete", help="Delete topic data, output, or artifacts")
    delete_parser.add_argument("delete_args", nargs=argparse.REMAINDER)

    # STATUS
    status_parser = sub.add_parser("status", help="Show topic status")
    status_parser.add_argument("topic")

    # CONFIG
    config_parser = sub.add_parser("config", help="Show effective config for topic")
    config_parser.add_argument("topic")

    # LIST
    sub.add_parser("list", help="List available topics")

    # INIT
    init_parser = sub.add_parser("init", help="Create new topic")
    init_parser.add_argument("topic")
    init_parser.add_argument("--title")
    init_parser.add_argument("--status", default="draft")
    init_parser.add_argument("--niche")
    init_parser.add_argument("--cluster")
    init_parser.add_argument("--episode", type=int)
    init_parser.add_argument("--overwrite", action="store_true")

    # RUN
    run_parser = sub.add_parser("run", help="Run pipeline")
    run_parser.add_argument("topic", nargs="?")
    run_parser.add_argument("--resume-from")
    run_parser.add_argument("--cluster")
    run_parser.add_argument("--dry-run", action="store_true")
    run_parser.add_argument("--mock", action="store_true")
    run_parser.add_argument("--fail-fast", action="store_true")
    run_parser.add_argument("--product", default="video", choices=["video", "etsy", "all"])

    return parser

def handle_queue(args) -> int:

    if args.queue_cmd == "add":
        add_to_queue(args.topic)
        return 0

    if args.queue_cmd == "list":
        list_queue()
        return 0

    if args.queue_cmd == "clear":
        clear_queue()
        return 0

    if args.queue_cmd == "run":

        topic = pop_next()

        if not topic:
            log("📭 Queue is empty")
            log("👉 Add topics:")
            log("   python -m cli.main queue add <topic>")
            log("👉 Or run cluster:")
            log("   python -m cli.main run --cluster <name>")
            return 0

        while topic:
            log(f"▶ Running from queue: {topic}")

            pr = run(
                topic=topic,
                mock=False,
                fail_fast=True,
                product="video",)

            if not pr.is_success():
                log(f"❌ Failed: {topic}")
                return 2

            topic = pop_next()

        log("✅ Queue finished")
        return 0

    log("Unknown queue command")
    return 2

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

class DeleteArgsError(Exception):
    pass


class DeleteArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        log(f"{self.prog}: {message}")
        raise DeleteArgsError


def handle_delete(delete_args: list[str]) -> int:
    if not delete_args:
        log("Delete target is required.")
        log("Legacy: python -m cli.main delete <topic>")
        log("Explicit: python -m cli.main delete topic <topic> --yes")
        return 2

    target = delete_args[0]

    # Preserve legacy delete behavior for existing scripts.
    if target not in {"topic", "data", "output", "artifact", "step", "locks", "result"}:
        if len(delete_args) != 1:
            log("Legacy delete accepts only one topic argument.")
            return 2

        delete_topic(target)
        return 0

    if len(delete_args) == 1:
        delete_topic(target)
        return 0

    if target == "topic":
        parser = build_delete_action_parser("delete topic")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing full topic delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_full(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "data":
        parser = build_delete_action_parser("delete data")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing data delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_data(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "output":
        parser = build_delete_action_parser("delete output")
        parser.add_argument("topic")
        add_yes_dry_run_args(parser)
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        if not parsed.yes and not parsed.dry_run:
            log("Refusing output delete without --yes")
            return 2

        return finish_delete_result(
            delete_topic_output(
                parsed.topic,
                yes=parsed.yes,
                dry_run=parsed.dry_run,
            )
        )

    if target == "artifact":
        parser = build_delete_action_parser("delete artifact")
        parser.add_argument("topic")
        parser.add_argument("--path", required=True)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_artifact(
                parsed.topic,
                parsed.path,
                force=parsed.force,
                dry_run=parsed.dry_run,
            )
        )

    if target == "step":
        parser = build_delete_action_parser("delete step")
        parser.add_argument("topic")
        parser.add_argument("--step", required=True)
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_step_artifacts(
                parsed.topic,
                parsed.step,
                force=parsed.force,
                dry_run=parsed.dry_run,
            )
        )

    if target == "locks":
        parser = build_delete_action_parser("delete locks")
        parser.add_argument("topic")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_locks(
                parsed.topic,
                dry_run=parsed.dry_run,
            )
        )

    if target == "result":
        parser = build_delete_action_parser("delete result")
        parser.add_argument("topic")
        parser.add_argument("--dry-run", action="store_true")
        parsed = parse_delete_args(parser, delete_args[1:])
        if parsed is None:
            return 2

        return finish_delete_result(
            delete_pipeline_result(
                parsed.topic,
                dry_run=parsed.dry_run,
            )
        )

    log(f"Unknown delete target: {target}")
    return 2


def build_delete_action_parser(prog: str) -> argparse.ArgumentParser:
    return DeleteArgumentParser(
        prog=f"python -m cli.main {prog}",
        add_help=True,
    )


def add_yes_dry_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--dry-run", action="store_true")


def parse_delete_args(
    parser: argparse.ArgumentParser,
    args: list[str],
) -> argparse.Namespace | None:
    try:
        return parser.parse_args(args)
    except DeleteArgsError:
        return None
    except SystemExit:
        return None


def finish_delete_result(result: dict) -> int:
    log(
        f"Delete {result['action']} | topic={result['topic']} | "
        f"dry_run={result['dry_run']}"
    )

    if result["deleted"]:
        label = "Would delete" if result["dry_run"] else "Deleted"
        for item in result["deleted"]:
            log(f"{label}: {item['path']}")

    for item in result["skipped"]:
        log(f"Skipped: {item['path']} ({item['reason']})")

    for warning in result["warnings"]:
        log(f"Warning: {warning}")

    for error in result["errors"]:
        log(f"Error: {error}")

    if result["success"]:
        log("Delete completed.")
        return 0

    log("Delete failed.")
    return 2

def handle_command(args) -> int:

    if args.command == "list":
        cmd_list()
        return 0

    if args.command == "status":
        cmd_status(args.topic)
        return 0

    if args.command == "config":
        cmd_config(args.topic)
        return 0

    if args.command == "lock":
        if args.step:
            lock_topic_step(args.topic, args.step)
            log(f"🔒 Locked step: {args.step}")
            return 0

        if args.artifact:
            lock_topic_artifact(args.topic, args.artifact)
            log(f"🔒 Locked artifact: {args.artifact}")
            return 0

        log("Specify --step or --artifact")
        return 2

    if args.command == "unlock":
        if args.step:
            unlock_topic_step(args.topic, args.step)
            log(f"🔓 Unlocked step: {args.step}")
            return 0

        if args.artifact:
            unlock_topic_artifact(args.topic, args.artifact)
            log(f"🔓 Unlocked artifact: {args.artifact}")
            return 0

        log("Specify --step or --artifact")
        return 2

    if args.command == "locks":
        data = get_topic_locks(args.topic)
        log(f"🔐 Locks for topic: {args.topic}")
        log(f"Steps: {data['steps']}")
        log(f"Artifacts: {data['artifacts']}")
        return 0

    if args.command == "update":
        pr = update_topic(
            topic=args.topic,
            step=args.step,
            mock=args.mock,
            fail_fast=args.fail_fast,)
        return 0 if pr.is_success() else 2

    if args.command == "update-file":
        pr = update_artifact(
            topic=args.topic,
            artifact=args.file,
            mock=args.mock,)
        return 0 if pr.is_success() else 2

    if args.command == "inspect":
        inspect_topic(args.topic)
        return 0

    if args.command == "clean":
        if args.all:
            clean_topic_output(args.topic)
            return 0

        if args.step:
            clean_step_output(args.topic, args.step)
            return 0

        log("Either --step or --all is required.")
        return 2

    if args.command == "init":
        init_topic(
            args.topic,
            title=args.title,
            status=args.status,
            niche=args.niche,
            cluster=args.cluster,
            episode=args.episode,
            overwrite=args.overwrite,
        )
        return 0

    if args.command == "queue":
        return handle_queue(args)

    if args.command == "health":
        print_health(args.topic)
        return 0

    if args.command == "delete":
        return handle_delete(args.delete_args)

    if args.command == "run":
        return handle_run(args)

    log(f"Unknown command: {args.command}")
    return 2

if __name__ == "__main__":
    sys.exit(main())
