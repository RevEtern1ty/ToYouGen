from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
from string import Formatter
from typing import Any
from uuid import uuid4

from core.infrastructure.storage.atomic import atomic_publish_files, atomic_write_text
from core.infrastructure.storage.paths import DATA_DIR, ensure_within_root
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt,
    build_scene_plan_prompt,
    build_scene_script_prompt,
    get_config_value,
)
from exceptions.validation import ValidationError


SUPPORTED_PROMPT_PURPOSES = ("outline", "scene_plan", "scene_script")
PROMPT_TEMPLATE_DIR_NAME = "prompts"
PROMPT_REVISION_DIR_NAME = "revisions"
TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
REVISION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

BASE_VARIABLES = {
    "purpose",
    "topic",
    "language",
    "style",
    "tone",
    "target_duration_sec",
    "words_per_minute",
    "scene_mode",
    "fixed_scene_count",
    "max_scenes",
    "images_per_scene",
}
PURPOSE_VARIABLES = {
    "outline": {"context_text", "facts_text"},
    "scene_plan": {"outline_json", "context_text", "facts_text"},
    "scene_script": {"outline_json", "scene_json", "facts_text", "scene_id", "scene_title"},
}
REQUIRED_VARIABLES = {
    "outline": {"topic", "context_text", "facts_text"},
    "scene_plan": {"topic", "outline_json", "context_text", "facts_text"},
    "scene_script": {"topic", "outline_json", "scene_json", "facts_text"},
}


def render_prompt_template(
    topic: str,
    purpose: str,
    *,
    fallback_prompt: str,
    variables: dict[str, Any],
    config: object | None = None,
) -> str:
    """Render the active topic template when present, otherwise return fallback."""

    purpose = validate_prompt_purpose(purpose)
    path = active_prompt_template_path(topic, purpose)
    if not path.exists():
        return fallback_prompt

    template = _read_template(path)
    validation = validate_template_text(template, purpose)
    if not validation["ok"]:
        raise ValidationError("; ".join(validation["errors"]))

    return render_template_text(
        template,
        purpose,
        build_template_context(topic, purpose, variables, config=config),
    )


def build_prompt_validation_report(
    topic: str,
    purpose: str | None = None,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    purposes = [validate_prompt_purpose(purpose)] if purpose else list(SUPPORTED_PROMPT_PURPOSES)
    templates = []

    for item in purposes:
        path = active_prompt_template_path(topic, item)
        if not path.exists():
            templates.append(
                {
                    "purpose": item,
                    "path": str(path),
                    "exists": False,
                    "ok": True,
                    "variables": [],
                    "errors": [],
                    "warnings": ["No active template; generation uses built-in prompt builder."],
                }
            )
            continue

        try:
            text = _read_template(path)
            validation = validate_template_text(text, item)
        except ValidationError as exc:
            validation = {
                "ok": False,
                "variables": [],
                "errors": [str(exc)],
                "warnings": [],
            }

        templates.append(
            {
                "purpose": item,
                "path": str(path),
                "exists": True,
                **validation,
            }
        )

    return {
        "topic": topic,
        "ok": all(item["ok"] for item in templates),
        "templates": templates,
    }


def validate_template_text(template: str, purpose: str) -> dict[str, Any]:
    purpose = validate_prompt_purpose(purpose)
    if not isinstance(template, str) or not template.strip():
        return {
            "ok": False,
            "variables": [],
            "errors": ["Template is empty."],
            "warnings": [],
        }

    try:
        variables, complex_fields = _template_variables(template)
        variables = sorted(variables)
    except ValueError as exc:
        return {
            "ok": False,
            "variables": [],
            "errors": [f"Template has invalid braces: {exc}"],
            "warnings": [],
        }

    allowed = BASE_VARIABLES | PURPOSE_VARIABLES[purpose]
    unknown = [name for name in variables if name not in allowed]
    missing = [name for name in sorted(REQUIRED_VARIABLES[purpose]) if name not in variables]
    errors = []
    warnings = []

    if unknown:
        errors.append("Unknown variables: " + ", ".join(unknown))
    if complex_fields:
        errors.append(
            "Template variables must use simple names: " + ", ".join(complex_fields)
        )
    if missing:
        warnings.append("Template does not reference recommended variables: " + ", ".join(missing))

    return {
        "ok": not errors,
        "variables": variables,
        "errors": errors,
        "warnings": warnings,
    }


def render_template_text(
    template: str,
    purpose: str,
    context: dict[str, Any],
) -> str:
    validation = validate_template_text(template, purpose)
    if not validation["ok"]:
        raise ValidationError("; ".join(validation["errors"]))

    try:
        return template.format(**context)
    except KeyError as exc:
        raise ValidationError(f"Template variable is unavailable: {exc}") from exc
    except ValueError as exc:
        raise ValidationError(f"Template render failed: {exc}") from exc


def import_prompt_template(
    topic: str,
    purpose: str,
    source: str,
) -> dict[str, Any]:
    purpose = validate_prompt_purpose(purpose)
    source_path = _resolve_user_input_file(source)
    try:
        template = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Could not read prompt template: {exc}") from exc

    validation = validate_template_text(template, purpose)
    if not validation["ok"]:
        raise ValidationError("; ".join(validation["errors"]))

    target = active_prompt_template_path(topic, purpose)
    atomic_write_text(target, template)
    revision = _write_prompt_revision(
        topic,
        purpose,
        template,
        event="import",
        source=str(source_path),
        target=target,
    )

    return {
        "topic": validate_topic_id(topic),
        "purpose": purpose,
        "source": str(source_path),
        "path": str(target),
        "validation": validation,
        "revision": revision,
    }


def export_prompt_template(
    topic: str,
    purpose: str,
    destination: str,
) -> dict[str, Any]:
    purpose = validate_prompt_purpose(purpose)
    source = active_prompt_template_path(topic, purpose)
    if not source.exists():
        raise ValidationError(
            f"No active template for {purpose}; import or activate one first."
        )

    destination_path = _resolve_user_output_file(destination)
    template = _read_template(source)
    atomic_write_text(destination_path, template)
    return {
        "topic": validate_topic_id(topic),
        "purpose": purpose,
        "source": str(source),
        "path": str(destination_path),
    }


def list_prompt_template_revisions(topic: str, purpose: str) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    purpose = validate_prompt_purpose(purpose)
    revision_dir = prompt_revision_dir(topic, purpose)
    revisions = []
    if revision_dir.exists():
        for meta_path in sorted(revision_dir.glob("*.meta.json")):
            metadata = _read_prompt_revision_metadata(meta_path)
            if metadata is None:
                continue
            if metadata["topic"] != topic or metadata["purpose"] != purpose:
                continue
            revision_id = metadata["revision_id"]
            content_path = prompt_revision_content_path(topic, purpose, revision_id)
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
        "purpose": purpose,
        "revision_dir": str(revision_dir),
        "revisions": revisions,
    }


def restore_prompt_template_revision(
    topic: str,
    purpose: str,
    revision_id: str,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    purpose = validate_prompt_purpose(purpose)
    revision_id = validate_revision_id(revision_id)
    source_path = prompt_revision_content_path(topic, purpose, revision_id)
    template = _read_required_revision(source_path, revision_id)
    validation = validate_template_text(template, purpose)
    if not validation["ok"]:
        raise ValidationError("; ".join(validation["errors"]))

    target = active_prompt_template_path(topic, purpose)
    atomic_write_text(target, template)
    revision = _write_prompt_revision(
        topic,
        purpose,
        template,
        event="restore",
        source=str(source_path),
        target=target,
        restored_from=revision_id,
    )
    return {
        "topic": topic,
        "purpose": purpose,
        "source": str(source_path),
        "path": str(target),
        "restored_from": revision_id,
        "validation": validation,
        "revision": revision,
    }


def build_prompt_diff_report(topic: str, purpose: str) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    purpose = validate_prompt_purpose(purpose)
    active_path = active_prompt_template_path(topic, purpose)
    context = build_template_context(
        topic,
        purpose,
        preview_prompt_variables(topic, purpose),
        config=None,
    )
    default_prompt = build_default_preview_prompt(topic, purpose)

    if active_path.exists():
        active_template = _read_template(active_path)
        active_prompt = render_template_text(active_template, purpose, context)
        active_exists = True
    else:
        active_prompt = default_prompt
        active_exists = False

    diff_lines = list(
        unified_diff(
            default_prompt.splitlines(),
            active_prompt.splitlines(),
            fromfile=f"default/{purpose}",
            tofile=f"active/{purpose}",
            lineterm="",
        )
    )
    return {
        "topic": topic,
        "purpose": purpose,
        "active_exists": active_exists,
        "active_path": str(active_path),
        "different": bool(diff_lines),
        "diff": diff_lines,
    }


def format_prompt_validation_report(report: dict[str, Any]) -> list[str]:
    lines = [f"Prompt templates | topic={report['topic']}", f"OK: {report['ok']}"]
    for template in report["templates"]:
        status = "ok" if template["ok"] else "error"
        exists = "active" if template["exists"] else "fallback"
        lines.append(f"- {template['purpose']}: {status} ({exists})")
        if template["variables"]:
            lines.append("  variables: " + ", ".join(template["variables"]))
        for warning in template["warnings"]:
            lines.append(f"  warning: {warning}")
        for error in template["errors"]:
            lines.append(f"  error: {error}")
    return lines


def format_prompt_diff_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Prompt diff | topic={report['topic']} | purpose={report['purpose']}",
        f"Active template: {report['active_exists']}",
        f"Different: {report['different']}",
    ]
    if not report["active_exists"]:
        lines.append("No active template; generation uses the built-in prompt builder.")
        return lines
    if report["diff"]:
        lines.extend(report["diff"])
    return lines


def format_prompt_revision_history(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Prompt revisions | topic={report['topic']} | purpose={report['purpose']}",
        f"Revision dir: {report['revision_dir']}",
    ]
    if not report["revisions"]:
        lines.append("No revisions.")
        return lines

    for revision in report["revisions"]:
        marker = "present" if revision["content_exists"] else "missing"
        lines.append(
            f"- {revision['revision_id']} | {revision['event']} | "
            f"{marker} | sha256={revision['sha256']}"
        )
    return lines


def build_template_context(
    topic: str,
    purpose: str,
    variables: dict[str, Any],
    *,
    config: object | None = None,
) -> dict[str, str]:
    purpose = validate_prompt_purpose(purpose)
    profile = _generation_profile(config)
    scene = variables.get("scene_json") if isinstance(variables.get("scene_json"), dict) else {}
    context = {
        "purpose": purpose,
        "topic": validate_topic_id(topic),
        "language": _string(profile["language"]),
        "style": _string(profile["style"]),
        "tone": _string(profile["tone"]),
        "target_duration_sec": _string(profile["target_duration_sec"]),
        "words_per_minute": _string(get_config_value(config, "script.words_per_minute", 145)),
        "scene_mode": _string(get_config_value(config, "script.scene_mode", "auto")),
        "fixed_scene_count": _string(get_config_value(config, "script.fixed_scene_count", "")),
        "max_scenes": _string(get_config_value(config, "script.max_scenes", 50)),
        "images_per_scene": _string(get_config_value(config, "script.scenes.images_per_scene", 2)),
        "context_text": _string(variables.get("context_text")),
        "facts_text": _string(variables.get("facts_text")),
        "outline_json": _json_text(variables.get("outline_json")),
        "scene_json": _json_text(variables.get("scene_json")),
        "scene_id": _string(scene.get("id") if isinstance(scene, dict) else ""),
        "scene_title": _string(scene.get("title") if isinstance(scene, dict) else ""),
    }
    return context


def preview_prompt_variables(topic: str, purpose: str) -> dict[str, Any]:
    purpose = validate_prompt_purpose(purpose)
    outline = {
        "topic": topic,
        "title": f"{topic} sample outline",
        "language": "en",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Introduce the topic.",
                "key_points": ["Sample local fact"],
                "estimated_duration_sec": 120,
            }
        ],
    }
    scene = {
        "id": "scene_001",
        "section_id": "section_001",
        "order": 1,
        "title": "Opening scene",
        "narration_goal": "Set up the story.",
        "narration": "",
        "duration_sec_estimate": 45,
        "visual_summary": "Simple establishing visuals.",
        "mood": "focused",
        "image_count": 2,
        "fact_claim_ids": [],
        "status": "planned",
    }
    return {
        "context_text": f"Example context for {topic}.",
        "facts_text": f"- fact_001: Example local fact for {topic}.",
        "outline_json": outline,
        "scene_json": scene,
    }


def build_default_preview_prompt(topic: str, purpose: str) -> str:
    values = preview_prompt_variables(topic, purpose)
    if purpose == "outline":
        return build_outline_prompt(
            topic=topic,
            context_text=values["context_text"],
            facts_text=values["facts_text"],
        )
    if purpose == "scene_plan":
        return build_scene_plan_prompt(
            topic=topic,
            outline_json=values["outline_json"],
            context_text=values["context_text"],
            facts_text=values["facts_text"],
        )
    if purpose == "scene_script":
        return build_scene_script_prompt(
            topic=topic,
            scene=values["scene_json"],
            outline_json=values["outline_json"],
            facts_text=values["facts_text"],
        )
    raise ValidationError(f"Unsupported prompt purpose: {purpose}")


def active_prompt_template_path(topic: str, purpose: str) -> Path:
    topic = validate_topic_id(topic)
    purpose = validate_prompt_purpose(purpose)
    return ensure_within_root(
        DATA_DIR / topic / PROMPT_TEMPLATE_DIR_NAME / f"{purpose}.txt",
        DATA_DIR / topic,
    )


def prompt_template_dir(topic: str) -> Path:
    topic = validate_topic_id(topic)
    return ensure_within_root(DATA_DIR / topic / PROMPT_TEMPLATE_DIR_NAME, DATA_DIR / topic)


def prompt_revision_dir(topic: str, purpose: str) -> Path:
    topic = validate_topic_id(topic)
    purpose = validate_prompt_purpose(purpose)
    return ensure_within_root(
        DATA_DIR / topic / PROMPT_TEMPLATE_DIR_NAME / PROMPT_REVISION_DIR_NAME / purpose,
        DATA_DIR / topic,
    )


def prompt_revision_content_path(topic: str, purpose: str, revision_id: str) -> Path:
    revision_id = validate_revision_id(revision_id)
    revision_dir = prompt_revision_dir(topic, purpose)
    return ensure_within_root(revision_dir / f"{revision_id}.txt", revision_dir)


def validate_prompt_purpose(purpose: str | None) -> str:
    normalized = str(purpose or "").strip()
    if normalized not in SUPPORTED_PROMPT_PURPOSES:
        raise ValidationError(
            "Prompt purpose must be one of: " + ", ".join(SUPPORTED_PROMPT_PURPOSES)
        )
    return normalized


def validate_topic_id(topic: str) -> str:
    topic_id = str(topic or "").strip()
    if not topic_id:
        raise ValidationError("Topic name is empty")
    if not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )
    return topic_id


def validate_revision_id(revision_id: str) -> str:
    normalized = str(revision_id or "").strip()
    if not normalized:
        raise ValidationError("Revision id is required")
    if not REVISION_ID_PATTERN.fullmatch(normalized):
        raise ValidationError("Invalid revision id")
    return normalized


def _read_template(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Could not read prompt template: {exc}") from exc


def _read_required_revision(path: Path, revision_id: str) -> str:
    if not path.exists() or not path.is_file():
        raise ValidationError(f"Prompt revision does not exist: {revision_id}")
    return _read_template(path)


def _write_prompt_revision(
    topic: str,
    purpose: str,
    template: str,
    *,
    event: str,
    source: str,
    target: Path,
    restored_from: str | None = None,
) -> dict[str, Any]:
    timestamp = datetime.now(timezone.utc)
    digest = sha256(template.encode("utf-8")).hexdigest()
    base_id = f"{timestamp.strftime('%Y%m%dT%H%M%S%fZ')}_{event}_{digest[:8]}"
    revision_id = base_id
    content_path = prompt_revision_content_path(topic, purpose, revision_id)
    meta_path = _prompt_revision_metadata_path(topic, purpose, revision_id)
    while content_path.exists() or meta_path.exists():
        revision_id = f"{base_id}_{uuid4().hex[:6]}"
        content_path = prompt_revision_content_path(topic, purpose, revision_id)
        meta_path = _prompt_revision_metadata_path(topic, purpose, revision_id)

    metadata = {
        "revision_id": revision_id,
        "event": event,
        "topic": topic,
        "purpose": purpose,
        "source": source,
        "target": str(target),
        "path": str(content_path),
        "sha256": digest,
        "size_chars": len(template),
        "timestamp": timestamp.isoformat(),
    }
    if restored_from:
        metadata["restored_from"] = restored_from

    atomic_publish_files(
        {
            content_path: lambda temp_path: temp_path.write_text(
                template,
                encoding="utf-8",
            ),
            meta_path: lambda temp_path: temp_path.write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False),
                encoding="utf-8",
            ),
        }
    )
    return metadata


def _prompt_revision_metadata_path(topic: str, purpose: str, revision_id: str) -> Path:
    revision_id = validate_revision_id(revision_id)
    revision_dir = prompt_revision_dir(topic, purpose)
    return ensure_within_root(
        revision_dir / f"{revision_id}.meta.json",
        revision_dir,
    )


def _read_prompt_revision_metadata(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    required = ("revision_id", "event", "topic", "purpose", "sha256", "timestamp")
    if any(not isinstance(data.get(field), str) or not data[field] for field in required):
        return None
    try:
        revision_id = validate_revision_id(data["revision_id"])
        topic = validate_topic_id(data["topic"])
        purpose = validate_prompt_purpose(data["purpose"])
    except ValidationError:
        return None
    return {
        "revision_id": revision_id,
        "event": data["event"],
        "topic": topic,
        "purpose": purpose,
        "source": data.get("source"),
        "target": data.get("target"),
        "sha256": data["sha256"],
        "size_chars": data.get("size_chars"),
        "timestamp": data["timestamp"],
        "restored_from": data.get("restored_from"),
    }


def _template_variables(template: str) -> tuple[set[str], list[str]]:
    variables = set()
    complex_fields = []
    formatter = Formatter()
    for _, field_name, _, _ in formatter.parse(template):
        if not field_name:
            continue
        if "." in field_name or "[" in field_name:
            complex_fields.append(field_name)
        root_name = field_name.split(".", 1)[0].split("[", 1)[0]
        variables.add(root_name)
    return variables, complex_fields


def _generation_profile(config: object | None) -> dict[str, Any]:
    return {
        "language": _first_config_value(
            config,
            ("script.language", "content.language", "language"),
            "en",
        ),
        "style": _first_config_value(
            config,
            ("script.style", "content.style", "target_style", "style"),
            "documentary",
        ),
        "tone": _first_config_value(
            config,
            ("script.tone", "content.tone", "target_tone", "tone"),
            "serious, narrative",
        ),
        "target_duration_sec": _first_config_value(
            config,
            (
                "script.target_duration_sec",
                "content.target_duration_sec",
                "target_duration_sec",
            ),
            1800,
        ),
    }


def _first_config_value(
    config: object | None,
    paths: tuple[str, ...],
    default: Any,
) -> Any:
    for path in paths:
        value = get_config_value(config, path, None)
        if value is not None and value != "":
            return value
    return default


def _json_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2, ensure_ascii=False)


def _string(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _resolve_user_input_file(path: str) -> Path:
    resolved = _resolve_user_path(path)
    if not resolved.exists() or not resolved.is_file():
        raise ValidationError(f"Prompt template file does not exist: {resolved}")
    return resolved


def _resolve_user_output_file(path: str) -> Path:
    resolved = _resolve_user_path(path)
    if resolved.exists() and not resolved.is_file():
        raise ValidationError(f"Output path is not a file: {resolved}")
    return resolved


def _resolve_user_path(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise ValidationError("File path is required.")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValidationError("Use a relative file path inside the project workspace.")
    if any(part == ".." for part in candidate.parts):
        raise ValidationError("File path must not contain '..'.")
    return ensure_within_root(Path.cwd() / candidate, Path.cwd())
