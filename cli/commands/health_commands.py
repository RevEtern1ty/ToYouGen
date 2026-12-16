"""Report input and artifact health for a registered topic."""

from core.application.pipeline_operation.health_pipeline import print_health


def handle_health(args) -> int:
    print_health(args.topic, product=args.product)
    return 0
