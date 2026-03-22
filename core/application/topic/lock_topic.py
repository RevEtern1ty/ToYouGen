from core.infrastructure.storage.lock_store import (lock_step,unlock_step,lock_artifact,unlock_artifact,load_locks,
)


def lock_topic_step(topic: str, step: str) -> None:
    lock_step(topic, step)


def unlock_topic_step(topic: str, step: str) -> None:
    unlock_step(topic, step)


def lock_topic_artifact(topic: str, artifact_rel_path: str) -> None:
    lock_artifact(topic, artifact_rel_path)


def unlock_topic_artifact(topic: str, artifact_rel_path: str) -> None:
    unlock_artifact(topic, artifact_rel_path)


def get_topic_locks(topic: str) -> dict:
    return load_locks(topic)