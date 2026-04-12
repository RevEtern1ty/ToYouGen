import json

from pathlib import Path
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.logging.logger import log


LOCKS_FILE_NAME = ".locks.json"


def locks_path(topic: str) -> Path:
    return OUTPUT_DIR / topic / LOCKS_FILE_NAME


def load_locks(topic: str) -> dict:
    path = locks_path(topic)

    if not path.exists():
        return {"topic": False,"steps": [], "artifacts": []}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))

    except Exception as e:
        log(f"⚠ Failed to read locks file for topic '{topic}',: {e}")
        log("⚠ Resetting locks to default state")

        return {
            "topic": False,
            "steps": [],
            "artifacts": []}

    return {
        "topic": data.get("topic", False),
        "steps": data.get("steps", []),
        "artifacts": data.get("artifacts", []),}


def save_locks(topic: str, data: dict) -> None:
    path = locks_path(topic)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",)

# Topic lock
def lock_topic(topic: str) -> None:
    data = load_locks(topic)
    data["topic"] = True
    save_locks(topic, data)


def unlock_topic(topic: str) -> None:
    data = load_locks(topic)
    data["topic"] = False
    save_locks(topic, data)

# Step lock
def lock_step(topic: str, step: str) -> None:
    data = load_locks(topic)

    if step not in data["steps"]:
        data["steps"].append(step)

    save_locks(topic, data)


def unlock_step(topic: str, step: str) -> None:
    data = load_locks(topic)

    data["steps"] = [s for s in data["steps"] if s != step]

    save_locks(topic, data)

# Artifact lock
def normalize_artifact(path: str) -> str:
    p = Path(path)

    # convert to relative path if absolute
    try:
        p = p.relative_to(OUTPUT_DIR)
    except Exception:
        pass

    return p.as_posix()

def lock_artifact(topic: str, artifact: str) -> None:
    data = load_locks(topic)

    normalized = normalize_artifact(artifact)

    if normalized not in data["artifacts"]:
        data["artifacts"].append(normalized)

    save_locks(topic, data)


def unlock_artifact(topic: str, artifact: str) -> None:
    data = load_locks(topic)

    normalized = normalize_artifact(artifact)

    data["artifacts"] = [
        a for a in data["artifacts"]
        if a != normalized
    ]

    save_locks(topic, data)


def is_topic_locked(topic: str) -> bool:
    return load_locks(topic)["topic"]

def is_step_locked(topic: str, step: str) -> bool:
    return step in load_locks(topic)["steps"]


def is_artifact_locked(topic: str, artifact: str) -> bool:
    normalized = normalize_artifact(artifact)
    return normalized in load_locks(topic)["artifacts"]

