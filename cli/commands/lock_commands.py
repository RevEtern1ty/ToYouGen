from core.application.topic.lock_topic import (
    get_topic_locks,
    lock_topic_artifact,
    lock_topic_step,
    unlock_topic_artifact,
    unlock_topic_step,
)
from core.infrastructure.logging.logger import log


def handle_lock(args) -> int:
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


def handle_unlock(args) -> int:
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


def handle_locks(args) -> int:
    data = get_topic_locks(args.topic)
    log(f"🔐 Locks for topic: {args.topic}")
    log(f"Steps: {data['steps']}")
    log(f"Artifacts: {data['artifacts']}")
    return 0
