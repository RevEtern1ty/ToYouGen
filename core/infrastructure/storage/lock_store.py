import json
from pathlib import Path

from core.infrastructure.storage.paths import OUTPUT_DIR


LOCKS_FILE_NAME = ".locks.json"


def _locks_path(topic: str) -> Path:
    return OUTPUT_DIR / topic / LOCKS_FILE_NAME


def load_locks(topic: str) -> dict:
    path = _locks_path(topic)

    if not path.exists():
        return {"steps": [], "artifacts": []}

    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "steps": data.get("steps", []),
        "artifacts": data.get("artifacts", []),
    }


def save_locks(topic: str, data: dict) -> None:
    path = _locks_path(topic)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def lock_step(topic: str, step: str) -> None:
    data = load_locks(topic)

    if step not in data["steps"]:
        data["steps"].append(step)

    save_locks(topic, data)


def unlock_step(topic: str, step: str) -> None:
    data = load_locks(topic)

    data["steps"] = [s for s in data["steps"] if s != step]

    save_locks(topic, data)


def lock_artifact(topic: str, artifact_rel_path: str) -> None:
    data = load_locks(topic)

    normalized = Path(artifact_rel_path).as_posix()

    if normalized not in data["artifacts"]:
        data["artifacts"].append(normalized)

    save_locks(topic, data)


def unlock_artifact(topic: str, artifact_rel_path: str) -> None:
    data = load_locks(topic)

    data["artifacts"] = [a for a in data["artifacts"] if a != artifact_rel_path]

    save_locks(topic, data)


def is_step_locked(topic: str, step: str) -> bool:
    return step in load_locks(topic)["steps"]


def is_artifact_locked(topic: str, artifact_rel_path: str) -> bool:
    normalized = Path(artifact_rel_path).as_posix()
    return normalized in load_locks(topic)["artifacts"]