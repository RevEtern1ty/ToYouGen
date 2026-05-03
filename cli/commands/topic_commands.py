from core.application.topic.topic_initializer import init_topic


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
