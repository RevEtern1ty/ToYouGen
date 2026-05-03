from __future__ import annotations

import re
import shutil
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.lock_store import load_locks
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError

TOPIC_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def new_delete_result(topic: str, action: str, dry_run: bool) -> dict[str, Any]:
    return {
        "success": False,
        "topic": topic,
        "action": action,
        "deleted": [],
        "skipped": [],
        "warnings": [],
        "errors": [],
        "dry_run": dry_run,
    }


def finalize_result(result: dict[str, Any]) -> dict[str, Any]:
    result["success"] = not result["errors"]
    return result


def add_warning(result: dict[str, Any], message: str) -> None:
    result["warnings"].append(message)
    log(f"Warning: {message}")


def add_error(result: dict[str, Any], message: str) -> None:
    result["errors"].append(message)
    log(f"Error: {message}")


def add_skipped(result: dict[str, Any], path: Path | str, reason: str) -> None:
    result["skipped"].append({"path": str(path), "reason": reason})
    log(f"Skipped: {path} ({reason})")


def validate_topic_name(topic: str) -> str:
    if topic is None:
        raise ValidationError("Topic name is missing")

    topic_name = str(topic).strip()
    if not topic_name:
        raise ValidationError("Topic name is empty")

    if not TOPIC_NAME_RE.fullmatch(topic_name):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )

    return topic_name


def validate_relative_output_path(path: str) -> str:
    if path is None:
        raise ValidationError("Artifact path is missing")

    raw = str(path).strip()
    if not raw:
        raise ValidationError("Artifact path is empty")

    if raw.startswith("/") or raw.startswith("\\"):
        raise ValidationError("Artifact path must not start with a slash")

    windows_path = PureWindowsPath(raw)
    if windows_path.drive:
        raise ValidationError("Artifact path must not include a drive letter")

    if Path(raw).is_absolute() or PurePosixPath(raw).is_absolute() or windows_path.is_absolute():
        raise ValidationError("Artifact path must be relative")

    normalized = raw.replace("\\", "/")
    posix_path = PurePosixPath(normalized)
    parts = posix_path.parts

    if not parts:
        raise ValidationError("Artifact path must name a file or directory")

    if any(part == ".." for part in parts):
        raise ValidationError("Artifact path must not contain '..'")

    return posix_path.as_posix()


def ensure_within_root(path: Path, root: Path) -> Path:
    root_resolved = root.resolve(strict=False)
    path_resolved = path.resolve(strict=False)

    try:
        path_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValidationError(f"Refusing to delete outside allowed root: {path}") from exc

    return path


def remove_file_or_dir(path: Path) -> bool:
    if not path.exists() and not path.is_symlink():
        return False

    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()

    return True


def delete_path_within_root(
    path: Path,
    root: Path,
    result: dict[str, Any],
    *,
    dry_run: bool,
) -> None:
    target = ensure_within_root(path, root)

    if not target.exists() and not target.is_symlink():
        add_skipped(result, target, "missing")
        return

    record_deleted(result, target, dry_run=dry_run)

    if dry_run:
        return

    remove_file_or_dir(target)


def safe_delete_artifact(
    topic: str,
    rel_path: str,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    result = new_delete_result(topic, "delete_artifact", dry_run)

    try:
        topic_name = validate_topic_name(topic)
        result["topic"] = topic_name
        normalized = validate_relative_output_path(rel_path)
        delete_artifact_path(
            topic_name,
            normalized,
            result,
            force=force,
            dry_run=dry_run,
        )
    except ValidationError as exc:
        add_error(result, str(exc))
    except OSError as exc:
        add_error(result, str(exc))

    return finalize_result(result)


def delete_artifact_path(
    topic: str,
    rel_path: str,
    result: dict[str, Any],
    *,
    force: bool,
    dry_run: bool,
) -> None:
    topic_dir = ensure_within_root(OUTPUT_DIR / topic, OUTPUT_DIR)
    normalized = validate_relative_output_path(rel_path)
    target = ensure_within_root(topic_dir / normalized, topic_dir)

    if not target.exists() and not target.is_symlink():
        add_skipped(result, target, "missing")
        return

    if not force:
        locked_by = artifact_lock_reason(topic, normalized)
        if locked_by:
            add_skipped(result, target, f"locked by {locked_by}")
            add_error(
                result,
                f"Refusing to delete locked artifact unless force=True: {normalized}",
            )
            return

    if target.is_dir() and not target.is_symlink():
        delete_directory_artifact(
            topic,
            target,
            topic_dir,
            result,
            force=force,
            dry_run=dry_run,
        )
        return

    record_deleted(result, target, dry_run=dry_run)

    if dry_run:
        return

    remove_file_or_dir(target)


def delete_directory_artifact(
    topic: str,
    target: Path,
    topic_dir: Path,
    result: dict[str, Any],
    *,
    force: bool,
    dry_run: bool,
) -> None:
    if force:
        record_deleted(result, target, dry_run=dry_run)
        if not dry_run:
            remove_file_or_dir(target)
        return

    for child in sorted(target.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        ensure_within_root(child, topic_dir)
        if child.is_dir() and not child.is_symlink():
            continue

        rel_child = child.relative_to(topic_dir).as_posix()
        locked_by = artifact_lock_reason(topic, rel_child)
        if locked_by:
            add_skipped(result, child, f"locked by {locked_by}")
            continue

        record_deleted(result, child, dry_run=dry_run)
        if not dry_run:
            remove_file_or_dir(child)

    directories = [
        item
        for item in target.rglob("*")
        if item.is_dir() and not item.is_symlink()
    ]
    directories.append(target)

    for directory in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        ensure_within_root(directory, topic_dir)
        rel_dir = directory.relative_to(topic_dir).as_posix()

        if artifact_lock_reason(topic, rel_dir):
            add_skipped(result, directory, "locked directory")
            continue

        if dry_run:
            if has_locked_descendant(topic, rel_dir):
                add_skipped(result, directory, "would remain because locked contents exist")
            else:
                record_deleted(result, directory, dry_run=True)
            continue

        try:
            directory.rmdir()
            record_deleted(result, directory, dry_run=False)
        except OSError:
            add_skipped(result, directory, "not empty")


def record_deleted(result: dict[str, Any], path: Path, *, dry_run: bool) -> None:
    kind = "directory" if path.is_dir() and not path.is_symlink() else "file"
    result["deleted"].append({"path": str(path), "type": kind})

    if dry_run:
        log(f"DRY-RUN delete: {path}")
    else:
        log(f"Deleted: {path}")


def artifact_lock_reason(topic: str, rel_path: str) -> str | None:
    normalized = rel_path.replace("\\", "/").strip("/")

    for locked in load_locks(topic).get("artifacts", []):
        lock_value = normalize_lock_value(topic, str(locked))
        if normalized == lock_value or normalized.startswith(f"{lock_value}/"):
            return lock_value

    return None


def has_locked_descendant(topic: str, rel_path: str) -> bool:
    normalized = rel_path.replace("\\", "/").strip("/")

    for locked in load_locks(topic).get("artifacts", []):
        lock_value = normalize_lock_value(topic, str(locked))
        if lock_value == normalized or lock_value.startswith(f"{normalized}/"):
            return True

    return False


def normalize_lock_value(topic: str, value: str) -> str:
    normalized = value.replace("\\", "/").strip("/")

    output_prefix = f"output/{topic}/"
    topic_prefix = f"{topic}/"

    if normalized.startswith(output_prefix):
        normalized = normalized[len(output_prefix):]
    elif normalized.startswith(topic_prefix):
        normalized = normalized[len(topic_prefix):]

    return normalized


__all__ = [
    "add_error",
    "add_skipped",
    "add_warning",
    "delete_artifact_path",
    "delete_path_within_root",
    "ensure_within_root",
    "finalize_result",
    "new_delete_result",
    "remove_file_or_dir",
    "safe_delete_artifact",
    "validate_relative_output_path",
    "validate_topic_name",
]
