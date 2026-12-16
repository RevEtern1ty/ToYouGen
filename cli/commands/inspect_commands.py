"""Show a summary of the generated script for a topic."""

from core.service.inspect_service import inspect_topic


def handle_inspect(args) -> int:
    inspect_topic(args.topic, product=args.product)
    return 0
