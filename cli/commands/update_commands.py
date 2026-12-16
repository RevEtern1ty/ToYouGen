"""Apply pipeline updates starting from a changed step or file."""

from core.application.pipeline_operation.update_pipeline import (
    update_artifact,
    update_topic,
)


def handle_update(args) -> int:
    pr = update_topic(
        topic=args.topic,
        step=args.step,
        mock=args.mock,
        fail_fast=args.fail_fast,
        product=args.product,)
    return 0 if pr.is_success() else 2


def handle_update_file(args) -> int:
    pr = update_artifact(
        topic=args.topic,
        artifact=args.file,
        mock=args.mock,
        product=args.product,)
    return 0 if pr.is_success() else 2
