from __future__ import annotations

import re
from typing import Any

from core.application.delete.delete_targets import (
    LOCKS_FILE_NAME,
    PIPELINE_RESULT_FILE_NAME,
    STEP_DELETE_TARGETS,
)
from core.application.delete.safe_delete import (
    add_error,
    add_skipped,
    delete_artifact_path,
    delete_path_within_root,
    finalize_result,
    new_delete_result,
    safe_delete_artifact,
    validate_topic_name,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, TOPICS_FILE
from core.infrastructure.storage.lock_store import is_step_locked, load_locks
from exceptions.validation import ValidationError

REGISTRY_KEY_RE = re.compile(r"^(['\"]?)(?P<key>[A-Za-z0-9_-]+)\1:\s*(?:#.*)?$")


def delete_topic_full(
    topic: str,
    *,
    yes: bool = False,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_topic_full", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name

        if not yes and not dry_run:
            add_error(result, "Refusing full topic delete without yes=True")
            return finalize_result(result)

        output_path = OUTPUT_DIR / topic_name
        if output_path.exists() and has_locks(topic_name) and not force:
            add_skipped(result, output_path, "locked output")
            add_error(result, "Refusing full topic delete with locks unless force=True")
            return finalize_result(result)

        delete_path_within_root(DATA_DIR / topic_name, DATA_DIR, result, dry_run=dry_run)
        delete_path_within_root(output_path, OUTPUT_DIR, result, dry_run=dry_run)
        delete_registry_entry(topic_name, result, dry_run=dry_run)
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_topic_data(
    topic: str,
    *,
    yes: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_topic_data", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name
        delete_path_within_root(DATA_DIR / topic_name, DATA_DIR, result, dry_run=dry_run)
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_topic_output(
    topic: str,
    *,
    yes: bool = False,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_topic_output", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name
        output_path = OUTPUT_DIR / topic_name

        if output_path.exists() and has_locks(topic_name) and not force:
            add_skipped(result, output_path, "locked output")
            add_error(result, "Refusing output delete with locks unless force=True")
            return finalize_result(result)

        delete_path_within_root(output_path, OUTPUT_DIR, result, dry_run=dry_run)
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_artifact(
    topic: str,
    artifact_path: str,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    return safe_delete_artifact(
        topic,
        artifact_path,
        force=force,
        dry_run=dry_run,
    )


def delete_step_artifacts(
    topic: str,
    step: str,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_step_artifacts", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name

        if step not in STEP_DELETE_TARGETS:
            allowed = ", ".join(sorted(STEP_DELETE_TARGETS))
            add_error(result, f"Unknown step '{step}'. Allowed: {allowed}")
            return finalize_result(result)

        if is_step_locked(topic_name, step) and not force:
            add_skipped(result, f"step:{step}", "locked step")
            add_error(result, f"Refusing to delete locked step unless force=True: {step}")
            return finalize_result(result)

        for rel_path in STEP_DELETE_TARGETS[step]:
            delete_artifact_path(
                topic_name,
                rel_path,
                result,
                force=force,
                dry_run=dry_run,
            )
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_locks(
    topic: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_locks", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name
        delete_path_within_root(
            OUTPUT_DIR / topic_name / LOCKS_FILE_NAME,
            OUTPUT_DIR,
            result,
            dry_run=dry_run,
        )
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_pipeline_result(
    topic: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_pipeline_result", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name
        delete_path_within_root(
            OUTPUT_DIR / topic_name / PIPELINE_RESULT_FILE_NAME,
            OUTPUT_DIR,
            result,
            dry_run=dry_run,
        )
    except (ValidationError, OSError) as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_registry_entry(
    topic: str,
    result: dict[str, Any],
    *,
    dry_run: bool,
) -> None:
    registry_record = f"topics.yaml:{topic}"

    if not TOPICS_FILE.exists():
        add_skipped(result, registry_record, "missing")
        return

    lines = TOPICS_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    start = find_registry_entry_start(lines, topic)

    if start is None:
        add_skipped(result, registry_record, "missing")
        return

    end = find_next_registry_entry_start(lines, start + 1)
    result["deleted"].append({"path": registry_record, "type": "registry_entry"})
    log(f"DRY-RUN delete: {registry_record}" if dry_run else f"Deleted: {registry_record}")

    if dry_run:
        return

    updated = lines[:start] + lines[end:]
    TOPICS_FILE.write_text("".join(updated), encoding="utf-8")


def has_locks(topic: str) -> bool:
    locks = load_locks(topic)
    return bool(locks.get("topic") or locks.get("steps") or locks.get("artifacts"))


def find_registry_entry_start(lines: list[str], topic: str) -> int | None:
    for index, line in enumerate(lines):
        match = REGISTRY_KEY_RE.match(line.rstrip("\r\n"))
        if match and match.group("key") == topic:
            return index

    return None


def find_next_registry_entry_start(lines: list[str], start: int) -> int:
    for index in range(start, len(lines)):
        line = lines[index]
        if line[:1].isspace():
            continue

        if REGISTRY_KEY_RE.match(line.rstrip("\r\n")):
            return index

    return len(lines)


__all__ = [
    "delete_artifact",
    "delete_locks",
    "delete_pipeline_result",
    "delete_step_artifacts",
    "delete_topic_data",
    "delete_topic_full",
    "delete_topic_output",
]
