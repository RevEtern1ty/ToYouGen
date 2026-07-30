from core.service.regeneration_service import (
    build_downstream_regeneration_plan,
    emit_downstream_regeneration_plan,
    regenerate_downstream,
)
from core.infrastructure.logging.logger import log


def handle_regenerate(args) -> int:
    if args.regenerate_cmd != "downstream":
        log(f"Unknown regenerate command: {args.regenerate_cmd}")
        return 2

    plan = build_downstream_regeneration_plan(
        args.topic,
        args.artifact_key,
        product=args.product,
    )

    if args.plan:
        emit_downstream_regeneration_plan(plan, json_output=args.json)
        return 0

    result = regenerate_downstream(
        args.topic,
        args.artifact_key,
        mock=args.mock,
        product=args.product,
        fail_fast=args.fail_fast,
    )
    if result is None:
        emit_downstream_regeneration_plan(plan, json_output=args.json)
        return 0
    return 0 if result.is_success() else 2
