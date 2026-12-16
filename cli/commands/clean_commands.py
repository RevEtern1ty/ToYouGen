"""Preview or apply cleanup of generated pipeline files."""

from core.application.pipeline_operation.clean_pipeline import (
    clean_step_output,
    clean_topic_output,
)
from core.infrastructure.logging.logger import log


def handle_clean(args) -> int:
    if args.all:
        clean_topic_output(args.topic)
        return 0

    if args.step:
        clean_step_output(args.topic, args.step)
        return 0

    log("Either --step or --all is required.")
    return 2
