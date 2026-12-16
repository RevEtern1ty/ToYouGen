"""Persist step and artifact locks for each topic."""

import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from exceptions.validation import ValidationError


LOCKS_FILE_NAME = ".locks.json"


def default_locks() -> dict:
    return {"topic": False, "steps": [], "artifacts": []}


def locks_path(topic: str) -> Path:
    topic = validate_topic_id(topic)
    return ensure_within_root(OUTPUT_DIR / topic / LOCKS_FILE_NAME, OUTPUT_DIR)


def load_locks(topic: str) -> dict:
    path = locks_path(topic)
    if not path.exists():
        return default_locks()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return validate_locks_data(topic, data)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid locks file for topic '{topic}': {exc}") from exc


def save_locks(topic: str, data: dict) -> None:
    path = locks_path(topic)
    data = validate_locks_data(topic, data)
    atomic_write_json(path, data)


def lock_topic(topic: str) -> None:
    data = load_locks(topic)
    data["topic"] = True
    save_locks(topic, data)


def unlock_topic(topic: str) -> None:
    data = load_locks(topic)
    data["topic"] = False
    save_locks(topic, data)


def lock_step(topic: str, step: str) -> None:
    data = load_locks(topic)
    if step not in data["steps"]:
        data["steps"].append(step)
    save_locks(topic, data)


def unlock_step(topic: str, step: str) -> None:
    data = load_locks(topic)
    data["steps"] = [stored for stored in data["steps"] if stored != step]
    save_locks(topic, data)


def normalize_artifact(path: str, topic: str | None = None) -> str:
    if path is None:
        raise ValidationError("Artifact path is missing")

    raw = str(path).strip()
    if not raw:
        raise ValidationError("Artifact path is empty")

    windows_path = PureWindowsPath(raw)
    portable_path = raw.replace("\\", "/")
    posix_path = PurePosixPath(portable_path)
    artifact_path = Path(portable_path)

    if windows_path.drive or windows_path.is_absolute() or posix_path.is_absolute():
        root = OUTPUT_DIR / topic if topic else OUTPUT_DIR
        try:
            artifact_path = (
                ensure_within_root(artifact_path, root)
                .resolve()
                .relative_to(root.resolve())
            )
        except (ValidationError, ValueError) as exc:
            raise ValidationError(
                "Artifact path must stay inside its topic output"
            ) from exc

    normalized = artifact_path.as_posix().strip("/")
    if not normalized or ".." in PurePosixPath(normalized).parts:
        raise ValidationError(
            "Artifact path must be relative and must not contain '..'"
        )

    if topic:
        for prefix in (f"output/{topic}/", f"{topic}/"):
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                break

    return normalized


def validate_locks_data(topic: str, data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("lock document root must be an object")

    topic_lock = data.get("topic", False)
    steps = data.get("steps", [])
    artifacts = data.get("artifacts", [])
    if not isinstance(topic_lock, bool):
        raise ValueError("topic lock must be boolean")
    if not isinstance(steps, list) or not all(
        isinstance(step, str) and step.strip() for step in steps
    ):
        raise ValueError("steps must be a list of non-empty strings")
    if not isinstance(artifacts, list) or not all(
        isinstance(artifact, str) and artifact.strip() for artifact in artifacts
    ):
        raise ValueError("artifacts must be a list of non-empty strings")

    return {
        "topic": topic_lock,
        "steps": list(dict.fromkeys(step.strip() for step in steps)),
        "artifacts": list(
            dict.fromkeys(normalize_artifact(artifact, topic) for artifact in artifacts)
        ),
    }


def lock_artifact(topic: str, artifact: str) -> None:
    data = load_locks(topic)
    normalized = normalize_artifact(artifact, topic)
    if normalized not in data["artifacts"]:
        data["artifacts"].append(normalized)
    save_locks(topic, data)


def unlock_artifact(topic: str, artifact: str) -> None:
    data = load_locks(topic)
    normalized = normalize_artifact(artifact, topic)
    data["artifacts"] = [
        stored for stored in data["artifacts"] if stored != normalized
    ]
    save_locks(topic, data)


def is_topic_locked(topic: str) -> bool:
    return load_locks(topic)["topic"]


def is_step_locked(topic: str, step: str) -> bool:
    return step in load_locks(topic)["steps"]


def is_artifact_locked(topic: str, artifact: str) -> bool:
    normalized = normalize_artifact(artifact, topic)
    return normalized in load_locks(topic)["artifacts"]
