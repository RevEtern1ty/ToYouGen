"""Store prompt snapshots, raw responses and candidate documents."""

from __future__ import annotations

import re
from pathlib import Path

from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.io import read_json, write_json, write_text

TEXT_GENERATION_DIR_NAME = "text_generation"
OUTLINE_CANDIDATES_DIR_NAME = "outline_candidates"
SCENE_PLAN_CANDIDATES_DIR_NAME = "scene_plan_candidates"
SCENE_SCRIPT_CANDIDATES_DIR_NAME = "scene_script_candidates"
PROMPTS_DIR_NAME = "prompts"
RAW_RESPONSES_DIR_NAME = "raw_responses"
PROVIDER_CALLS_DIR_NAME = "provider_calls"

OUTLINE_SELECTED_FILE_NAME = "outline_selected.json"
SCENES_SELECTED_FILE_NAME = "scenes_selected.json"
SCENE_SCRIPTS_SELECTED_FILE_NAME = "scene_scripts_selected.json"

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def get_text_generation_dir(
    topic: str,
    output_dir: Path | None = None,
) -> Path:
    return _topic_root(topic, output_dir)


def get_outline_candidates_dir(
    topic: str,
    output_dir: Path | None = None,
) -> Path:
    return _topic_root(topic, output_dir) / OUTLINE_CANDIDATES_DIR_NAME


def get_scene_plan_candidates_dir(
    topic: str,
    output_dir: Path | None = None,
) -> Path:
    return _topic_root(topic, output_dir) / SCENE_PLAN_CANDIDATES_DIR_NAME


def get_scene_script_candidates_dir(
    topic: str,
    output_dir: Path | None = None,
) -> Path:
    return _topic_root(topic, output_dir) / SCENE_SCRIPT_CANDIDATES_DIR_NAME


def get_prompts_dir(
    topic: str,
    output_dir: Path | None = None,
) -> Path:
    return _topic_root(topic, output_dir) / PROMPTS_DIR_NAME


def get_raw_responses_dir(
    topic: str,
    group: str | None = None,
    output_dir: Path | None = None,
) -> Path:
    root = _topic_root(topic, output_dir) / RAW_RESPONSES_DIR_NAME
    if group is None:
        return root
    _validate_filename_part(group, "group")
    return root / group


def get_provider_calls_dir(
    topic: str,
    group: str,
    output_dir: Path | None = None,
) -> Path:
    _validate_filename_part(group, "group")
    return _topic_root(topic, output_dir) / PROVIDER_CALLS_DIR_NAME / group


def next_candidate_path(directory: Path, prefix: str, suffix: str = ".json") -> Path:
    _validate_filename_part(prefix, "prefix")
    _validate_suffix(suffix)

    existing_numbers = [
        number
        for path in sorted(directory.glob(f"{prefix}*{suffix}"))
        if (number := _candidate_number(path.name, prefix, suffix)) is not None
    ]
    next_number = (max(existing_numbers) + 1) if existing_numbers else 1
    candidate_path = directory / f"{prefix}{next_number:03d}{suffix}"

    if candidate_path.exists():
        raise FileExistsError(f"Candidate artifact already exists: {candidate_path}")
    return candidate_path


def save_outline_candidate(
    topic: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    directory = get_outline_candidates_dir(topic, output_dir)
    path = next_candidate_path(directory, "outline_")
    return _write_json_within_topic(topic, path, data, output_dir)


def save_selected_outline(
    topic: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    path = get_text_generation_dir(topic, output_dir) / OUTLINE_SELECTED_FILE_NAME
    return _write_json_within_topic(topic, path, data, output_dir)


def save_scene_plan_candidate(
    topic: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    directory = get_scene_plan_candidates_dir(topic, output_dir)
    path = next_candidate_path(directory, "scenes_")
    return _write_json_within_topic(topic, path, data, output_dir)


def save_selected_scene_plan(
    topic: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    path = get_text_generation_dir(topic, output_dir) / SCENES_SELECTED_FILE_NAME
    return _write_json_within_topic(topic, path, data, output_dir)


def save_scene_script_candidate(
    topic: str,
    scene_id: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    _validate_filename_part(scene_id, "scene_id")
    directory = get_scene_script_candidates_dir(topic, output_dir)
    path = next_candidate_path(directory, f"{scene_id}_v")
    return _write_json_within_topic(topic, path, data, output_dir)


def save_selected_scene_scripts(
    topic: str,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    path = (
        get_text_generation_dir(topic, output_dir)
        / SCENE_SCRIPTS_SELECTED_FILE_NAME
    )
    return _write_json_within_topic(topic, path, data, output_dir)


def save_prompt(
    topic: str,
    name: str,
    prompt_text: str,
    output_dir: Path | None = None,
) -> Path:
    _validate_filename_part(name, "name")
    directory = get_prompts_dir(topic, output_dir)
    path = next_candidate_path(directory, f"{name}_", suffix=".txt")
    return _write_text_within_topic(topic, path, prompt_text, output_dir)


def save_raw_response(
    topic: str,
    group: str,
    response_text: str,
    *,
    prefix: str | None = None,
    output_dir: Path | None = None,
) -> Path:
    _validate_filename_part(group, "group")
    if not isinstance(response_text, str):
        raise ValueError("response_text must be a string")

    candidate_prefix = prefix or f"{group}_"
    directory = get_raw_responses_dir(topic, group, output_dir)
    path = next_candidate_path(directory, candidate_prefix, suffix=".txt")
    return _write_text_within_topic(
        topic,
        path,
        response_text,
        output_dir,
    )


def save_provider_call(
    topic: str,
    group: str,
    metadata: dict,
    *,
    prefix: str | None = None,
    output_dir: Path | None = None,
) -> Path:
    if not isinstance(metadata, dict):
        raise ValueError("provider call metadata must be an object")
    candidate_prefix = prefix or f"{group}_"
    directory = get_provider_calls_dir(topic, group, output_dir)
    path = next_candidate_path(directory, candidate_prefix)
    return _write_json_within_topic(topic, path, metadata, output_dir)


def load_selected_outline(topic: str) -> dict:
    path = get_text_generation_dir(topic) / OUTLINE_SELECTED_FILE_NAME
    return _read_json_within_topic(topic, path)


def load_selected_scene_plan(topic: str) -> dict:
    path = get_text_generation_dir(topic) / SCENES_SELECTED_FILE_NAME
    return _read_json_within_topic(topic, path)


def load_selected_scene_scripts(topic: str) -> dict:
    path = get_text_generation_dir(topic) / SCENE_SCRIPTS_SELECTED_FILE_NAME
    return _read_json_within_topic(topic, path)


def _topic_root(topic: str, output_dir: Path | None = None) -> Path:
    _validate_topic(topic)
    output_root = Path(output_dir) if output_dir is not None else OUTPUT_DIR
    root = output_root / topic / TEXT_GENERATION_DIR_NAME
    return _ensure_within(root, output_root / topic)


def _write_json_within_topic(
    topic: str,
    path: Path,
    data: dict,
    output_dir: Path | None = None,
) -> Path:
    safe_path = _ensure_within(path, _topic_root(topic, output_dir))
    return write_json(safe_path, data)


def _write_text_within_topic(
    topic: str,
    path: Path,
    text: str,
    output_dir: Path | None = None,
) -> Path:
    safe_path = _ensure_within(path, _topic_root(topic, output_dir))
    return write_text(safe_path, text)


def _read_json_within_topic(topic: str, path: Path) -> dict:
    safe_path = _ensure_within(path, _topic_root(topic))
    return read_json(safe_path)


def _candidate_number(filename: str, prefix: str, suffix: str) -> int | None:
    if not filename.startswith(prefix) or not filename.endswith(suffix):
        return None

    raw_number = filename[len(prefix) : len(filename) - len(suffix)]
    if not re.fullmatch(r"\d{3}", raw_number):
        return None
    return int(raw_number)


def _validate_topic(topic: str) -> None:
    if not isinstance(topic, str) or not topic:
        raise ValueError("topic must be a non-empty string")

    topic_path = Path(topic)
    if topic_path.is_absolute() or len(topic_path.parts) != 1:
        raise ValueError("topic must be a single directory name")

    if topic in {".", ".."}:
        raise ValueError("topic must not be a relative path segment")


def _validate_filename_part(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} must be a non-empty string")

    if Path(value).is_absolute() or len(Path(value).parts) != 1:
        raise ValueError(f"{field_name} must be a filename-safe value")

    if not _SAFE_NAME_RE.fullmatch(value):
        raise ValueError(f"{field_name} must contain only letters, numbers, underscores, and hyphens")


def _validate_suffix(suffix: str) -> None:
    if not isinstance(suffix, str) or not suffix.startswith("."):
        raise ValueError("suffix must start with '.'")

    if Path(suffix).is_absolute() or len(Path(suffix).parts) != 1:
        raise ValueError("suffix must be a filename suffix")

    if not re.fullmatch(r"\.[A-Za-z0-9]+", suffix):
        raise ValueError("suffix must contain only letters and numbers after '.'")


def _ensure_within(path: Path, root: Path) -> Path:
    resolved_path = path.resolve()
    resolved_root = root.resolve()

    if resolved_path != resolved_root and resolved_root not in resolved_path.parents:
        raise ValueError(f"Path escapes expected root: {path}")

    return path
