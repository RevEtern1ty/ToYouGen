from core.application.topic.topic_initializer import init_topic
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import update_status


def handle_init(args) -> int:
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


def handle_set_status(args) -> int:
    update_status(args.topic, args.status)
    log(f"Topic status updated | topic={args.topic} | status={args.status}")
    return 0
