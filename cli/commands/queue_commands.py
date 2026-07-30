from core.infrastructure.logging.logger import log
from core.service.queue_service import (
    add_to_queue,
    clear_queue,
    list_queue,
    peek_next,
    pop_next,
)


def run(**kwargs):
    from core.pipeline.pipeline import run as pipeline_run

    return pipeline_run(**kwargs)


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

        topic = peek_next()

        if not topic:
            log("[QUEUE] Queue is empty")
            log("[QUEUE] Add topics:")
            log("   python -m cli.main queue add <topic>")
            log("[QUEUE] Or run cluster:")
            log("   python -m cli.main run --cluster <name>")
            return 0

        while topic:
            log(f"[RUN] Running from queue: {topic}")

            pr = run(
                topic=topic,
                mock=args.mock,
                fail_fast=True,
                product=args.product,)

            if not pr.is_success() or not pr.steps:
                log(f"[ERROR] Failed: {topic}")
                return 2

            pop_next(expected_topic=topic)
            topic = peek_next()

        log("[OK] Queue finished")
        return 0

    log("Unknown queue command")
    return 2
