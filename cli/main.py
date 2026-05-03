from exceptions.base import ToYouGenError
from core.infrastructure.logging.logger import log
from cli.parser import build_parser
from cli.commands.config_commands import cmd_config
from cli.commands.delete_commands import handle_delete
from cli.commands.list_commands import cmd_list
from cli.commands.queue_commands import handle_queue
from cli.commands.run_commands import handle_run
from cli.commands.status_commands import cmd_status
from core.application.topic.topic_initializer import init_topic
from core.application.pipeline_operation.health_pipeline import print_health
from core.service.inspect_service import inspect_topic
from core.application.pipeline_operation.clean_pipeline import clean_topic_output, clean_step_output
from core.application.pipeline_operation.update_pipeline import update_topic,update_artifact
from core.application.topic.lock_topic import (lock_topic_step,unlock_topic_step,lock_topic_artifact,unlock_topic_artifact,get_topic_locks,)

import sys
import traceback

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
