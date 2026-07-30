from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from difflib import unified_diff
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.infrastructure.storage.atomic import (
    atomic_publish_files,
    atomic_write_json,
    atomic_write_text,
)
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, ensure_within_root
from core.pipeline.artifacts.artifacts import (
    OUTLINE_PATH,
    SCENES_PATH,
    SCENE_SCRIPTS_PATH,
    SCRIPT_PATH,
    artifact_path,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.production.content.text_generation.models import (
    OutlineDocument,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.validators import (
    validate_assembled_script,
    validate_outline,
    validate_scene_scripts,
    validate_scene_scripts_against_plan,
    validate_scenes,
    validate_scenes_against_outline,
)
from exceptions.validation import ValidationError


EDITABLE_ARTIFACT_KEYS = (OUTLINE_PATH, SCENES_PATH, SCENE_SCRIPTS_PATH, SCRIPT_PATH)
EDITABLE_STATES = ("draft", "approved")
DIFF_SOURCES = ("legacy", "draft", "approved")
EDITABLE_ROOT_NAME = "editable_artifacts"
REVISION_DIR_NAME = "revisions"
SELECTED_MIRROR_PATHS = {
    OUTLINE_PATH: "text_generation/outline_selected.json",
    SCENES_PATH: "text_generation/scenes_selected.json",
    SCENE_SCRIPTS_PATH: "text_generation/scene_scripts_selected.json",
}
TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def import_editable_artifact(
    topic: str,
    key: str,
    state: str,
    source: str,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    state = validate_editable_state(state)
    source_path = _resolve_user_input_file(source)
    text = _read_text(source_path)
    _validate_editable_text(topic, key, text)

    target = editable_artifact_path(topic, key, state)
    atomic_write_text(target, text)
    metadata = _write_editable_metadata(
        topic,
        key,
        state,
        source=str(source_path),
        target=target,
    )
    revision = _write_editable_revision(
        topic,
        key,
        state,
        text,
        event="import",
        source=str(source_path),
        target=target,
    )
    return {
        "topic": topic,
        "key": key,
        "state": state,
        "source": str(source_path),
        "path": str(target),
        "metadata": metadata,
        "revision": revision,
    }


def approve_editable_artifact(topic: str, key: str) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    draft_path = editable_artifact_path(topic, key, "draft")
    text = _read_required_editable_text(draft_path, "draft")
    _validate_editable_text(topic, key, text)

    approved_path = editable_artifact_path(topic, key, "approved")
    atomic_write_text(approved_path, text)
    metadata = _write_editable_metadata(
        topic,
        key,
        "approved",
        source=str(draft_path),
        target=approved_path,
    )
    revision = _write_editable_revision(
        topic,
        key,
        "approved",
        text,
        event="approve",
        source=str(draft_path),
        target=approved_path,
    )
    return {
        "topic": topic,
        "key": key,
        "state": "approved",
        "source": str(draft_path),
        "path": str(approved_path),
        "metadata": metadata,
        "revision": revision,
    }


def publish_editable_artifact(
    topic: str,
    key: str,
    source_state: str = "approved",
    product: str = DEFAULT_PRODUCT,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    source_state = validate_editable_state(source_state)
    source_path = editable_artifact_path(topic, key, source_state)
    text = _read_required_editable_text(source_path, source_state)
    _validate_editable_text(topic, key, text)

    published_paths = _publish_legacy_artifact(topic, key, text)
    target = published_paths[0]
    _validate_legacy_target(topic, key, target)
    metadata = _write_editable_metadata(
        topic,
        key,
        source_state,
        source=str(source_path),
        target=target,
        event="publish",
    )
    revision = _write_editable_revision(
        topic,
        key,
        source_state,
        text,
        event="publish",
        source=str(source_path),
        target=target,
    )
    return {
        "topic": topic,
        "key": key,
        "source": source_state,
        "source_path": str(source_path),
        "path": str(target),
        "published_paths": [str(path) for path in published_paths],
        "metadata": metadata,
        "revision": revision,
        "downstream_regeneration": _build_downstream_regeneration_plan(
            topic,
            key,
            product=product,
        ),
    }


def list_editable_artifact_revisions(topic: str, key: str) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    revision_dir = editable_revision_dir(topic, key)
    revisions = []
    if revision_dir.exists():
        for meta_path in sorted(revision_dir.glob("*.meta.json")):
            metadata = _read_revision_metadata(meta_path)
            if metadata is None:
                continue
            if metadata["topic"] != topic or metadata["key"] != key:
                continue
            revision_id = metadata["revision_id"]
            content_path = editable_revision_content_path(topic, key, revision_id)
            revisions.append(
                {
                    **metadata,
                    "path": str(content_path),
                    "meta_path": str(meta_path),
                    "content_exists": content_path.exists() and content_path.is_file(),
                }
            )

    revisions.sort(key=lambda item: item.get("timestamp") or "", reverse=True)
    return {
        "topic": topic,
        "key": key,
        "revision_dir": str(revision_dir),
        "revisions": revisions,
    }


def restore_editable_artifact_revision(
    topic: str,
    key: str,
    revision_id: str,
    target_state: str,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    revision_id = validate_revision_id(revision_id)
    target_state = validate_editable_state(target_state)
    source_path = editable_revision_content_path(topic, key, revision_id)
    text = _read_required_source_text(source_path, f"revision {revision_id}")
    _validate_editable_text(topic, key, text)

    target = editable_artifact_path(topic, key, target_state)
    atomic_write_text(target, text)
    metadata = _write_editable_metadata(
        topic,
        key,
        target_state,
        source=str(source_path),
        target=target,
        event="restore",
    )
    revision = _write_editable_revision(
        topic,
        key,
        target_state,
        text,
        event="restore",
        source=str(source_path),
        target=target,
        restored_from=revision_id,
    )
    return {
        "topic": topic,
        "key": key,
        "state": target_state,
        "source": str(source_path),
        "path": str(target),
        "restored_from": revision_id,
        "metadata": metadata,
        "revision": revision,
    }


def build_editable_artifact_diff(
    topic: str,
    key: str,
    from_source: str,
    to_source: str,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    from_source = validate_diff_source(from_source)
    to_source = validate_diff_source(to_source)

    from_path = artifact_source_path(topic, key, from_source)
    to_path = artifact_source_path(topic, key, to_source)
    from_text = _read_required_source_text(from_path, from_source)
    to_text = _read_required_source_text(to_path, to_source)
    diff_lines = list(
        unified_diff(
            from_text.splitlines(),
            to_text.splitlines(),
            fromfile=f"{from_source}/{key}",
            tofile=f"{to_source}/{key}",
            lineterm="",
        )
    )
    return {
        "topic": topic,
        "key": key,
        "from": from_source,
        "to": to_source,
        "from_path": str(from_path),
        "to_path": str(to_path),
        "different": bool(diff_lines),
        "diff": diff_lines,
    }


def build_editable_artifact_status(topic: str, key: str) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    sources = []
    for source in DIFF_SOURCES:
        path = artifact_source_path(topic, key, source)
        exists = path.exists() and path.is_file()
        sources.append(
            {
                "source": source,
                "path": str(path),
                "exists": exists,
                "sha256": _sha256_text(_read_text(path)) if exists else None,
            }
        )
    return {
        "topic": topic,
        "key": key,
        "supported_keys": list(EDITABLE_ARTIFACT_KEYS),
        "sources": sources,
    }


def format_editable_artifact_status(report: dict[str, Any]) -> list[str]:
    lines = [f"Editable artifact | topic={report['topic']} | key={report['key']}"]
    for source in report["sources"]:
        marker = "present" if source["exists"] else "missing"
        suffix = f" | sha256={source['sha256']}" if source["sha256"] else ""
        lines.append(f"- {source['source']}: {marker} | {source['path']}{suffix}")
    return lines


def format_editable_revision_history(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Editable revisions | topic={report['topic']} | key={report['key']}",
        f"Revision dir: {report['revision_dir']}",
    ]
    if not report["revisions"]:
        lines.append("No revisions.")
        return lines

    for revision in report["revisions"]:
        marker = "present" if revision["content_exists"] else "missing"
        lines.append(
            f"- {revision['revision_id']} | {revision['event']} | "
            f"{revision['state']} | {marker} | sha256={revision['sha256']}"
        )
    return lines


def format_editable_artifact_diff(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Artifact diff | topic={report['topic']} | key={report['key']}",
        f"From: {report['from']} | {report['from_path']}",
        f"To: {report['to']} | {report['to_path']}",
        f"Different: {report['different']}",
    ]
    lines.extend(report["diff"])
    return lines


def format_editable_artifact_action(message: str, report: dict[str, Any]) -> list[str]:
    lines = [
        message,
        f"Topic: {report['topic']}",
        f"Artifact: {report['key']}",
        f"Path: {report['path']}",
    ]
    if "source" in report:
        lines.append(f"Source: {report['source']}")
    if report.get("revision"):
        lines.append(f"Revision: {report['revision']['revision_id']}")
    downstream = report.get("downstream_regeneration")
    if downstream:
        lines.append("Downstream regeneration:")
        lines.append(f"Product: {downstream['product']}")
        if downstream["no_op"]:
            lines.append("No downstream steps need rebuilding.")
        else:
            lines.append(f"Start step: {downstream['start_step']}")
            lines.append("Clean/rebuild steps: " + ", ".join(downstream["downstream_steps"]))
            lines.append(
                "Plan command: python -m cli.main "
                + " ".join(downstream["plan_command_tail"])
            )
            lines.append(
                "Run command: python -m cli.main "
                + " ".join(downstream["run_command_tail"])
            )
    return lines


def editable_artifact_path(topic: str, key: str, state: str) -> Path:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    state = validate_editable_state(state)
    suffix = Path(artifact_path(key)).suffix or ".txt"
    return ensure_within_root(
        DATA_DIR / topic / EDITABLE_ROOT_NAME / key / f"{state}{suffix}",
        DATA_DIR / topic,
    )


def editable_revision_dir(topic: str, key: str) -> Path:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    return ensure_within_root(
        DATA_DIR / topic / EDITABLE_ROOT_NAME / key / REVISION_DIR_NAME,
        DATA_DIR / topic,
    )


def editable_revision_content_path(topic: str, key: str, revision_id: str) -> Path:
    revision_id = validate_revision_id(revision_id)
    suffix = Path(artifact_path(validate_editable_artifact_key(key))).suffix or ".txt"
    revision_dir = editable_revision_dir(topic, key)
    return ensure_within_root(revision_dir / f"{revision_id}{suffix}", revision_dir)


def legacy_artifact_path(topic: str, key: str) -> Path:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    return ensure_within_root(OUTPUT_DIR / topic / artifact_path(key), OUTPUT_DIR / topic)


def selected_mirror_path(topic: str, key: str) -> Path | None:
    topic = validate_topic_id(topic)
    key = validate_editable_artifact_key(key)
    selected_path = SELECTED_MIRROR_PATHS.get(key)
    if selected_path is None:
        return None
    return ensure_within_root(OUTPUT_DIR / topic / selected_path, OUTPUT_DIR / topic)


def artifact_source_path(topic: str, key: str, source: str) -> Path:
    source = validate_diff_source(source)
    if source == "legacy":
        return legacy_artifact_path(topic, key)
    return editable_artifact_path(topic, key, source)


def validate_topic_id(topic: str) -> str:
    topic_id = str(topic or "").strip()
    if not topic_id:
        raise ValidationError("Topic name is empty")
    if not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )
    return topic_id


def validate_editable_artifact_key(key: str) -> str:
    normalized = str(key or "").strip()
    if normalized not in EDITABLE_ARTIFACT_KEYS:
        raise ValidationError(
            "Editable artifact key must be one of: " + ", ".join(EDITABLE_ARTIFACT_KEYS)
        )
    return normalized


def validate_editable_state(state: str) -> str:
    normalized = str(state or "").strip()
    if normalized not in EDITABLE_STATES:
        raise ValidationError("Editable state must be one of: " + ", ".join(EDITABLE_STATES))
    return normalized


def validate_revision_id(revision_id: str) -> str:
    normalized = str(revision_id or "").strip()
    if not normalized:
        raise ValidationError("Revision id is required")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", normalized):
        raise ValidationError("Invalid revision id")
    return normalized


def validate_diff_source(source: str) -> str:
    normalized = str(source or "").strip()
    if normalized not in DIFF_SOURCES:
        raise ValidationError("Artifact source must be one of: " + ", ".join(DIFF_SOURCES))
    return normalized


def _validate_editable_text(topic: str, key: str, text: str) -> None:
    if key == SCRIPT_PATH:
        validate_assembled_script(text)
        return
    if key == OUTLINE_PATH:
        outline = _decode_json_document(text, "outline", OutlineDocument.from_dict)
        validate_outline(outline, expected_topic=topic)
        return
    if key == SCENES_PATH:
        scenes = _decode_json_document(text, "scenes", ScenesDocument.from_dict)
        validate_scenes(scenes, expected_topic=topic)
        _validate_scenes_against_available_outline(topic, scenes)
        return
    if key == SCENE_SCRIPTS_PATH:
        scripts = _decode_json_document(
            text,
            "scene scripts",
            SceneScriptsDocument.from_dict,
        )
        validate_scene_scripts(scripts, expected_topic=topic)
        _validate_scene_scripts_against_available_scenes(topic, scripts)
        return
    raise ValidationError(f"Unsupported editable artifact key: {key}")


def _validate_legacy_target(topic: str, key: str, path: Path) -> None:
    text = _read_text(path)
    _validate_editable_text(topic, key, text)
    selected_path = selected_mirror_path(topic, key)
    if selected_path is not None:
        if not selected_path.exists() or not selected_path.is_file():
            raise ValidationError(f"Selected mirror was not published: {selected_path}")
        if selected_path.read_text(encoding="utf-8") != text:
            raise ValidationError(f"Selected mirror does not match legacy artifact: {selected_path}")


def _publish_legacy_artifact(topic: str, key: str, text: str) -> tuple[Path, ...]:
    target = legacy_artifact_path(topic, key)
    selected_path = selected_mirror_path(topic, key)
    if selected_path is None:
        atomic_write_text(target, text)
        return (target,)

    return atomic_publish_files(
        {
            target: lambda temp_path: temp_path.write_text(text, encoding="utf-8"),
            selected_path: lambda temp_path: temp_path.write_text(text, encoding="utf-8"),
        }
    )


def _write_editable_metadata(
    topic: str,
    key: str,
    state: str,
    *,
    source: str,
    target: Path,
    event: str = "store",
) -> dict[str, Any]:
    text = _read_text(target)
    metadata = {
        "event": event,
        "topic": topic,
        "key": key,
        "state": state,
        "source": source,
        "target": str(target),
        "sha256": _sha256_text(text),
        "size_chars": len(text),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    metadata_name = (
        f"{state}.meta.json"
        if event == "store"
        else f"{event}_{state}.meta.json"
    )
    metadata_path = ensure_within_root(
        DATA_DIR / topic / EDITABLE_ROOT_NAME / key / metadata_name,
        DATA_DIR / topic,
    )
    atomic_write_json(metadata_path, metadata)
    return metadata


def _write_editable_revision(
    topic: str,
    key: str,
    state: str,
    text: str,
    *,
    event: str,
    source: str,
    target: Path,
    restored_from: str | None = None,
) -> dict[str, Any]:
    timestamp = datetime.now(timezone.utc)
    sha256 = _sha256_text(text)
    base_id = (
        f"{timestamp.strftime('%Y%m%dT%H%M%S%fZ')}_"
        f"{event}_{state}_{sha256[:8]}"
    )
    revision_id = base_id
    content_path = editable_revision_content_path(topic, key, revision_id)
    meta_path = _revision_metadata_path(topic, key, revision_id)
    while content_path.exists() or meta_path.exists():
        revision_id = f"{base_id}_{uuid4().hex[:6]}"
        content_path = editable_revision_content_path(topic, key, revision_id)
        meta_path = _revision_metadata_path(topic, key, revision_id)
    metadata = {
        "revision_id": revision_id,
        "event": event,
        "topic": topic,
        "key": key,
        "state": state,
        "source": source,
        "target": str(target),
        "path": str(content_path),
        "sha256": sha256,
        "size_chars": len(text),
        "timestamp": timestamp.isoformat(),
    }
    if restored_from:
        metadata["restored_from"] = restored_from

    atomic_publish_files(
        {
            content_path: lambda temp_path: temp_path.write_text(text, encoding="utf-8"),
            meta_path: lambda temp_path: temp_path.write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False),
                encoding="utf-8",
            ),
        }
    )
    return metadata


def _revision_metadata_path(topic: str, key: str, revision_id: str) -> Path:
    revision_id = validate_revision_id(revision_id)
    revision_dir = editable_revision_dir(topic, key)
    return ensure_within_root(
        revision_dir / f"{revision_id}.meta.json",
        revision_dir,
    )


def _read_revision_metadata(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    revision_id = data.get("revision_id")
    try:
        revision_id = validate_revision_id(revision_id)
    except ValidationError:
        return None

    required = ("event", "topic", "key", "state", "sha256", "timestamp")
    if any(not isinstance(data.get(field), str) or not data[field] for field in required):
        return None
    try:
        topic = validate_topic_id(data["topic"])
        key = validate_editable_artifact_key(data["key"])
        state = validate_editable_state(data["state"])
    except ValidationError:
        return None
    return {
        "revision_id": revision_id,
        "event": data["event"],
        "topic": topic,
        "key": key,
        "state": state,
        "source": data.get("source"),
        "target": data.get("target"),
        "sha256": data["sha256"],
        "size_chars": data.get("size_chars"),
        "timestamp": data["timestamp"],
        "restored_from": data.get("restored_from"),
    }


def _read_required_editable_text(path: Path, state: str) -> str:
    if not path.exists() or not path.is_file():
        raise ValidationError(f"No {state} editable artifact exists: {path}")
    return _read_text(path)


def _read_required_source_text(path: Path, source: str) -> str:
    if not path.exists() or not path.is_file():
        raise ValidationError(f"No {source} artifact exists: {path}")
    return _read_text(path)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Could not read artifact: {path} | {exc}") from exc


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _decode_json_document(text: str, label: str, factory):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid {label} JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationError(f"{label} JSON must be an object")
    try:
        return factory(data)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid {label} document: {exc}") from exc


def _validate_scenes_against_available_outline(
    topic: str,
    scenes: ScenesDocument,
) -> None:
    outline = _load_available_outline(topic)
    if outline is not None:
        validate_scenes_against_outline(scenes, outline)


def _validate_scene_scripts_against_available_scenes(
    topic: str,
    scripts: SceneScriptsDocument,
) -> None:
    scenes = _load_available_scenes(topic)
    if scenes is not None:
        validate_scene_scripts_against_plan(scripts, scenes)


def _load_available_outline(topic: str) -> OutlineDocument | None:
    for source in ("approved", "legacy", "draft"):
        path = artifact_source_path(topic, OUTLINE_PATH, source)
        if path.exists() and path.is_file():
            return _decode_json_document(
                _read_text(path),
                f"{source} outline",
                OutlineDocument.from_dict,
            )
    return None


def _load_available_scenes(topic: str) -> ScenesDocument | None:
    for source in ("approved", "legacy", "draft"):
        path = artifact_source_path(topic, SCENES_PATH, source)
        if path.exists() and path.is_file():
            return _decode_json_document(
                _read_text(path),
                f"{source} scenes",
                ScenesDocument.from_dict,
            )
    return None


def _resolve_user_input_file(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise ValidationError("File path is required.")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValidationError("Use a relative file path inside the project workspace.")
    if any(part == ".." for part in candidate.parts):
        raise ValidationError("File path must not contain '..'.")
    resolved = ensure_within_root(Path.cwd() / candidate, Path.cwd())
    if not resolved.exists() or not resolved.is_file():
        raise ValidationError(f"Artifact source file does not exist: {resolved}")
    return resolved


def _build_downstream_regeneration_plan(topic: str, key: str, *, product: str) -> dict[str, Any]:
    from core.service.regeneration_service import build_downstream_regeneration_plan

    return build_downstream_regeneration_plan(topic, key, product=product)
