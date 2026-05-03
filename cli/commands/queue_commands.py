from core.infrastructure.logging.logger import log
from core.pipeline.pipeline import run
from core.service.queue_service import add_to_queue, clear_queue, list_queue, pop_next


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
