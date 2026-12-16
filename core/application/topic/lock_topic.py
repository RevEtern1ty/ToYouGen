"""Resolve step and artifact locks and update their stored state."""

from core.infrastructure.storage.lock_store import (lock_step,unlock_step,lock_artifact,unlock_artifact,load_locks,
)
from core.pipeline.artifacts.artifacts import ARTIFACTS_BY_KEY
from core.pipeline.registry.step_registry import pipeline_step_names
from exceptions.validation import ValidationError


def validate_lock_step(step: str) -> str:
    allowed = pipeline_step_names("all")
    if step not in allowed:
        raise ValidationError(f"Unknown lock step '{step}'. Allowed: {list(allowed)}")
    return step


def resolve_artifact_lock(artifact: str) -> str:
    spec = ARTIFACTS_BY_KEY.get(artifact)
    return spec.path if spec else artifact


def lock_topic_step(topic: str, step: str) -> None:
    lock_step(topic, validate_lock_step(step))


def unlock_topic_step(topic: str, step: str) -> None:
    unlock_step(topic, validate_lock_step(step))


def lock_topic_artifact(topic: str, artifact_rel_path: str) -> None:
    lock_artifact(topic, resolve_artifact_lock(artifact_rel_path))


def unlock_topic_artifact(topic: str, artifact_rel_path: str) -> None:
    unlock_artifact(topic, resolve_artifact_lock(artifact_rel_path))


def get_topic_locks(topic: str) -> dict:
    return load_locks(topic)
