"""Verify artifact completeness and the consistency of related files."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from core.pipeline.artifacts.artifacts import (
    ARTIFACTS_BY_KEY,
    AUDIO_META_PATH,
    AUDIO_PATH,
    CLAIMS_PATH,
    FACTS_PATH,
    IMAGES_DIR,
    MARKDOWN_PATH,
    METADATA_PATH,
    OUTLINE_PATH,
    PDF_PATH,
    SCENES_PATH,
    SCENE_SCRIPTS_PATH,
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    SHORTS_DIR,
    VIDEO_PATH,
)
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
from core.production.content.script_fact_check.models import (
    FACT_REPORT_SCHEMA_VERSION,
    MATCHER_VERSION,
    SUPPORT_TYPES,
    derive_fact_report_status,
)
from core.production.content.script_integrity import (
    calculate_file_sha256,
    calculate_script_sha256,
    is_sha256,
)
from core.production.content.validate_script import MIN_SCRIPT_CHARS
from core.production.products.etsy.generate_markdown import build_markdown
from exceptions.validation import ValidationError

CLAIM_FIELDS = frozenset(
    {
        "id",
        "text",
        "reason",
        "priority",
        "search_query",
        "detected_entities",
        "detected_numbers",
        "detected_dates",
        "language",
        "language_confidence",
    }
)
FACT_REPORT_FIELDS = frozenset(
    {
        "schema_version",
        "status",
        "topic",
        "script_sha256",
        "verification_scope",
        "internet_verification_performed",
        "evidence_count",
        "evidence_source_types",
        "claims_checked",
        "supported",
        "insufficient",
        "contradicted",
        "not_checkable",
        "results",
        "limitations",
        "warnings",
        "errors",
        "blockers",
        "matcher_version",
        "tokenizer_version",
        "language",
        "extraction_metrics",
        "freshness_status",
        "artifact_kind",
        "artifact_id",
        "revision_id",
        "content_sha256",
    }
)
FACT_RESULT_FIELDS = frozenset(
    {
        "claim_id",
        "claim",
        "verdict",
        "confidence",
        "evidence",
        "reason",
        "support_type",
        "contradiction_state",
        "claim_language",
        "matcher_version",
        "evidence_matches",
        "confidence_components",
    }
)
EVIDENCE_FIELDS = frozenset(
    {"source_id", "source_type", "title", "path", "snippet", "score"}
)
EVIDENCE_OPTIONAL_FIELDS = frozenset(
    {
        "source_date",
        "author",
        "url",
        "trust",
        "chunk_index",
        "source_excerpt",
    }
)
EVIDENCE_MATCH_FIELDS = frozenset(
    {
        "evidence",
        "source_span",
        "coverage",
        "support_score",
        "contradiction_signals",
    }
)
SOURCE_SPAN_FIELDS = frozenset(
    {"source_id", "start_char", "end_char", "text"}
)
COVERAGE_FIELDS = frozenset(
    {
        "claim_token_count",
        "source_token_count",
        "overlap_token_count",
        "meaningful_token_coverage",
        "source_span_coverage",
        "shared_meaningful_tokens",
    }
)
SCRIPT_VALIDATION_FIELDS = frozenset(
    {
        "valid",
        "script_path",
        "script_sha256",
        "char_count",
        "word_count",
        "line_count",
        "min_script_chars",
        "mock",
        "timestamp",
    }
)
SCRIPT_VALIDATION_OPTIONAL_FIELDS = frozenset({"context_keys"})
FACT_FIELDS = frozenset(
    {
        "id",
        "text",
        "verified",
        "verification_scope",
        "source_type",
        "source_path",
        "internet_verified",
    }
)
AUDIO_METADATA_FIELDS = frozenset(
    {
        "duration_sec",
        "char_count",
        "size_bytes",
        "script_sha256",
        "audio_sha256",
        "mock",
        "timestamp",
    }
)
VIDEO_METADATA_FIELDS = frozenset(
    {
        "topic",
        "title",
        "description",
        "tags",
        "line_count",
        "script_sha256",
        "video_sha256",
        "mock",
        "timestamp",
    }
)
IMAGE_METADATA_FIELDS = frozenset(
    {
        "count",
        "scene_count",
        "images_per_scene",
        "requested_count",
        "script_sha256",
        "files",
        "duration_sec",
        "mock",
        "timestamp",
    }
)
COLLECTION_FILE_FIELDS = frozenset({"name", "size_bytes", "sha256"})
VIDEO_ARTIFACT_METADATA_FIELDS = frozenset(
    {
        "audio_sha256",
        "image_manifest_sha256",
        "video_sha256",
        "size_bytes",
        "mock",
        "timestamp",
    }
)
SHORTS_METADATA_FIELDS = frozenset(
    {"count", "video_sha256", "files", "mock", "timestamp"}
)
PDF_METADATA_FIELDS = frozenset(
    {
        "script_sha256",
        "markdown_sha256",
        "pdf_sha256",
        "size_bytes",
        "line_count",
        "mock",
        "timestamp",
    }
)


def is_complete_artifact(key: str, path: str | Path) -> bool:
    try:
        validate_artifact(key, path)
    except Exception:
        return False
    return True


def validate_artifact(key: str, path: str | Path) -> None:
    if key not in ARTIFACTS_BY_KEY:
        raise ValidationError(f"Unknown artifact key: {key}")

    spec = ARTIFACTS_BY_KEY[key]
    artifact_path = Path(path)

    if spec.kind == "file":
        _require_file(artifact_path)
    elif spec.kind == "directory":
        _require_directory_with_files(artifact_path, spec.patterns)
    else:
        raise ValidationError(f"Unknown artifact kind: {spec.kind}")

    if key == FACTS_PATH:
        _validate_facts(artifact_path)
    elif key == OUTLINE_PATH:
        _validate_outline_artifact(artifact_path)
        _validate_selected_outline(artifact_path)
    elif key == SCENES_PATH:
        _validate_scenes_artifact(artifact_path)
        _validate_selected_scenes(artifact_path)
    elif key == SCENE_SCRIPTS_PATH:
        _validate_scene_scripts_artifact(artifact_path)
        _validate_selected_scene_scripts(artifact_path)
    elif key == SCRIPT_PATH:
        validate_assembled_script(artifact_path.read_text(encoding="utf-8"))
    elif key == SCRIPT_VALIDATION_PATH:
        _validate_script_validation(artifact_path)
    elif key == CLAIMS_PATH:
        _validate_claims(artifact_path)
    elif key == SCRIPT_FACT_REPORT_PATH:
        _validate_script_fact_report(artifact_path)
    elif key == AUDIO_META_PATH:
        _validate_audio_metadata(artifact_path)
    elif key == METADATA_PATH:
        _validate_video_metadata(artifact_path)
    elif key == IMAGES_DIR:
        _validate_image_collection(artifact_path)
    elif key == VIDEO_PATH:
        _validate_video_artifact(artifact_path)
    elif key == SHORTS_DIR:
        _validate_shorts_collection(artifact_path)
    elif key == MARKDOWN_PATH:
        _validate_markdown_artifact(artifact_path)
    elif key == PDF_PATH:
        _validate_pdf_artifact(artifact_path)
    elif key == AUDIO_PATH:
        return


def _require_file(path: Path) -> None:
    if not path.exists():
        raise ValidationError(f"Artifact file not found: {path}")
    if not path.is_file():
        raise ValidationError(f"Artifact path is not a file: {path}")
    if path.stat().st_size <= 0:
        raise ValidationError(f"Artifact file is empty: {path}")


def _require_directory_with_files(path: Path, patterns: tuple[str, ...]) -> None:
    if not path.exists():
        raise ValidationError(f"Artifact directory not found: {path}")
    if not path.is_dir():
        raise ValidationError(f"Artifact path is not a directory: {path}")
    matching_files = [
        file_path
        for pattern in patterns
        for file_path in path.glob(pattern)
        if file_path.is_file() and file_path.stat().st_size > 0
    ]
    if not matching_files:
        raise ValidationError(f"Artifact directory has no expected files: {path}")


def _validate_facts(path: Path) -> None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValidationError(f"facts.yaml contains invalid YAML: {path}") from exc
    if not isinstance(data, list) or not data:
        raise ValidationError(f"facts.yaml must contain a non-empty list: {path}")

    fact_ids: list[str] = []
    for fact in data:
        if not isinstance(fact, dict):
            raise ValidationError(f"facts.yaml entries must be objects: {path}")
        _require_exact_fields(fact, FACT_FIELDS, "facts.yaml entry", path)
        fact_id = fact.get("id")
        if not isinstance(fact_id, str) or not fact_id.strip():
            raise ValidationError(f"facts.yaml entries must contain id: {path}")
        if not isinstance(fact.get("text"), str) or not fact["text"].strip():
            raise ValidationError(f"facts.yaml entries must contain text: {path}")
        if fact.get("verified") is not True:
            raise ValidationError(
                f"facts.yaml entries must declare verified=true: {path}"
            )
        if fact.get("verification_scope") != "local_context_only":
            raise ValidationError(
                f"facts.yaml must declare local_context_only scope: {path}"
            )
        if fact.get("source_type") != "context":
            raise ValidationError(
                f"facts.yaml entries must declare context source_type: {path}"
            )
        source_path = fact.get("source_path")
        if not isinstance(source_path, str) or not source_path.strip():
            raise ValidationError(
                f"facts.yaml entries must contain source_path: {path}"
            )
        if fact.get("internet_verified") is not False:
            raise ValidationError(
                f"facts.yaml must declare internet_verified false: {path}"
            )
        fact_ids.append(fact_id)

    if len(fact_ids) != len(set(fact_ids)):
        raise ValidationError(f"facts.yaml ids must be unique: {path}")


def _validate_outline_artifact(path: Path) -> None:
    outline = _decode_structured_document(
        path,
        "outline",
        OutlineDocument.from_dict,
    )
    validate_outline(outline)


def _validate_scenes_artifact(path: Path) -> None:
    scenes = _decode_structured_document(
        path,
        "scenes",
        ScenesDocument.from_dict,
    )
    validate_scenes(scenes)
    outline_path = path.parent / "outline.json"
    if outline_path.exists() and outline_path.is_file():
        outline = _decode_structured_document(
            outline_path,
            "outline",
            OutlineDocument.from_dict,
        )
        validate_scenes_against_outline(scenes, outline)


def _validate_scene_scripts_artifact(path: Path) -> None:
    scene_scripts = _decode_structured_document(
        path,
        "scene scripts",
        SceneScriptsDocument.from_dict,
    )
    validate_scene_scripts(scene_scripts)
    scenes_path = path.parent / "scenes.json"
    if scenes_path.exists() and scenes_path.is_file():
        scenes = _decode_structured_document(
            scenes_path,
            "scenes",
            ScenesDocument.from_dict,
        )
        validate_scene_scripts_against_plan(scene_scripts, scenes)


def _validate_selected_outline(path: Path) -> None:
    selected_path = _selected_path(path, "outline_selected.json")
    _validate_outline_artifact(selected_path)
    _require_matching_json(path, selected_path, "outline")


def _validate_selected_scenes(path: Path) -> None:
    selected_path = _selected_path(path, "scenes_selected.json")
    _validate_scenes_artifact(selected_path)
    _require_matching_json(path, selected_path, "scenes")


def _validate_selected_scene_scripts(path: Path) -> None:
    selected_path = _selected_path(path, "scene_scripts_selected.json")
    _validate_scene_scripts_artifact(selected_path)
    _require_matching_json(path, selected_path, "scene scripts")


def _selected_path(path: Path, filename: str) -> Path:
    return path.parent / "text_generation" / filename


def _require_matching_json(path: Path, selected_path: Path, label: str) -> None:
    canonical = _read_json_object(path)
    selected = _read_json_object(selected_path)
    if canonical != selected:
        raise ValidationError(
            f"{label} artifact does not match selected artifact: "
            f"{path} != {selected_path}"
        )


def _validate_script_validation(path: Path) -> None:
    data = _read_json_object(path)
    _require_exact_fields(
        data,
        SCRIPT_VALIDATION_FIELDS,
        "script_validation.json",
        path,
        optional_fields=SCRIPT_VALIDATION_OPTIONAL_FIELDS,
    )
    if data.get("valid") is not True:
        raise ValidationError(f"script_validation.json must have valid=true: {path}")

    script_path = path.parent / "script.txt"
    _require_file(script_path)
    recorded_path = data.get("script_path")
    if not isinstance(recorded_path, str) or not recorded_path.strip():
        raise ValidationError(f"script_validation.json missing script_path: {path}")
    if Path(recorded_path).resolve() != script_path.resolve():
        raise ValidationError(
            f"script_validation.json script_path does not match script.txt: {path}"
        )
    _validate_script_hash(data, path, "script_validation.json")

    script = script_path.read_text(encoding="utf-8")
    script_text = script.strip()
    expected_counts = {
        "char_count": len(script_text),
        "word_count": len(script_text.split()),
        "line_count": len(
            [line for line in script.splitlines() if line.strip()]
        ),
    }
    for field, expected in expected_counts.items():
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value != expected:
            raise ValidationError(
                f"script_validation.json {field} does not match script.txt: {path}"
            )
    if data.get("min_script_chars") != MIN_SCRIPT_CHARS:
        raise ValidationError(
            f"script_validation.json min_script_chars is stale: {path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"script_validation.json mock must be boolean: {path}")

    timestamp = data.get("timestamp")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"script_validation.json timestamp must be ISO-8601: {path}"
        ) from exc
    if parsed_timestamp.tzinfo is None:
        raise ValidationError(
            f"script_validation.json timestamp must include timezone: {path}"
        )

    context_keys = data.get("context_keys")
    if context_keys is not None and (
        not isinstance(context_keys, list)
        or not all(isinstance(item, str) and item.strip() for item in context_keys)
        or context_keys != sorted(set(context_keys))
    ):
        raise ValidationError(
            "script_validation.json context_keys must be sorted unique strings: "
            f"{path}"
        )


def _validate_audio_metadata(path: Path) -> None:
    data = _read_json_object(path)
    _require_exact_fields(data, AUDIO_METADATA_FIELDS, "audio.json", path)

    script_path = path.parent / "script.txt"
    audio_path = path.parent / "audio.mp3"
    _require_file(script_path)
    _require_file(audio_path)

    duration = data.get("duration_sec")
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or duration < 0
    ):
        raise ValidationError(
            f"audio.json duration_sec must be non-negative: {path}"
        )

    script_text = script_path.read_text(encoding="utf-8").strip()
    char_count = data.get("char_count")
    if (
        isinstance(char_count, bool)
        or not isinstance(char_count, int)
        or char_count != len(script_text)
    ):
        raise ValidationError(
            f"audio.json char_count does not match script.txt: {path}"
        )

    size_bytes = data.get("size_bytes")
    if (
        isinstance(size_bytes, bool)
        or not isinstance(size_bytes, int)
        or size_bytes != audio_path.stat().st_size
    ):
        raise ValidationError(
            f"audio.json size_bytes does not match audio.mp3: {path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"audio.json mock must be boolean: {path}")

    _validate_iso_timestamp(data.get("timestamp"), "audio.json", path)
    _validate_file_hash(
        data.get("script_sha256"),
        script_path,
        "audio.json script_sha256",
        path,
    )
    _validate_file_hash(
        data.get("audio_sha256"),
        audio_path,
        "audio.json audio_sha256",
        path,
    )


def _validate_video_metadata(path: Path) -> None:
    data = _read_json_object(path)
    _require_exact_fields(data, VIDEO_METADATA_FIELDS, "metadata.json", path)

    script_path = path.parent / "script.txt"
    video_path = path.parent / "video.mp4"
    _require_file(script_path)
    _require_file(video_path)
    _validate_video_artifact(video_path)

    topic = path.parent.name
    script = script_path.read_text(encoding="utf-8").strip()
    lines = script.splitlines()
    expected = {
        "topic": topic,
        "title": topic.replace("_", " ").title(),
        "description": " ".join(lines[:3]),
        "tags": [topic, "history", "documentary"],
        "line_count": len(lines),
    }
    line_count = data.get("line_count")
    if isinstance(line_count, bool) or not isinstance(line_count, int):
        raise ValidationError(f"metadata.json line_count must be an integer: {path}")
    for field, expected_value in expected.items():
        if data.get(field) != expected_value:
            raise ValidationError(
                f"metadata.json {field} does not match current topic/script: {path}"
            )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"metadata.json mock must be boolean: {path}")

    _validate_iso_timestamp(data.get("timestamp"), "metadata.json", path)
    _validate_file_hash(
        data.get("script_sha256"),
        script_path,
        "metadata.json script_sha256",
        path,
    )
    _validate_file_hash(
        data.get("video_sha256"),
        video_path,
        "metadata.json video_sha256",
        path,
    )


def _validate_image_collection(path: Path) -> None:
    metadata_path = path / "image.json"
    data = _read_json_object(metadata_path)
    _require_exact_fields(
        data,
        IMAGE_METADATA_FIELDS,
        "image.json",
        metadata_path,
    )

    count_fields = ("count", "scene_count", "images_per_scene", "requested_count")
    for field in count_fields:
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                f"image.json {field} must be a positive integer: {metadata_path}"
            )
    if data["requested_count"] != data["scene_count"] * data["images_per_scene"]:
        raise ValidationError(
            f"image.json requested_count does not match plan: {metadata_path}"
        )
    if data["count"] != data["requested_count"]:
        raise ValidationError(
            f"image.json count does not match requested_count: {metadata_path}"
        )

    duration = data.get("duration_sec")
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or duration < 0
    ):
        raise ValidationError(
            f"image.json duration_sec must be non-negative: {metadata_path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"image.json mock must be boolean: {metadata_path}")
    _validate_iso_timestamp(data.get("timestamp"), "image.json", metadata_path)

    script_path = path.parent / "script.txt"
    _require_file(script_path)
    _validate_file_hash(
        data.get("script_sha256"),
        script_path,
        "image.json script_sha256",
        metadata_path,
    )

    manifest = data.get("files")
    if not isinstance(manifest, list) or len(manifest) != data["count"]:
        raise ValidationError(
            f"image.json files must match count: {metadata_path}"
        )
    manifest_names: list[str] = []
    for entry in manifest:
        if not isinstance(entry, dict):
            raise ValidationError(
                f"image.json file entries must be objects: {metadata_path}"
            )
        _require_exact_fields(
            entry,
            COLLECTION_FILE_FIELDS,
            "image.json file entry",
            metadata_path,
        )
        name = entry.get("name")
        if (
            not isinstance(name, str)
            or not name.strip()
            or Path(name).name != name
        ):
            raise ValidationError(
                f"image.json file name must be a basename: {metadata_path}"
            )
        image_path = path / name
        _require_file(image_path)
        size_bytes = entry.get("size_bytes")
        if (
            isinstance(size_bytes, bool)
            or not isinstance(size_bytes, int)
            or size_bytes != image_path.stat().st_size
        ):
            raise ValidationError(
                f"image.json size_bytes does not match {name}: {metadata_path}"
            )
        _validate_file_hash(
            entry.get("sha256"),
            image_path,
            f"image.json sha256 for {name}",
            metadata_path,
        )
        manifest_names.append(name)

    if len(manifest_names) != len(set(manifest_names)):
        raise ValidationError(f"image.json file names must be unique: {metadata_path}")
    spec = ARTIFACTS_BY_KEY[IMAGES_DIR]
    actual_names = {
        file_path.name
        for pattern in spec.patterns
        for file_path in path.glob(pattern)
        if file_path.is_file()
    }
    if set(manifest_names) != actual_names:
        raise ValidationError(
            f"image.json files do not match image collection: {metadata_path}"
        )


def _validate_video_artifact(path: Path) -> None:
    metadata_path = path.parent / "video.json"
    data = _read_json_object(metadata_path)
    _require_exact_fields(
        data,
        VIDEO_ARTIFACT_METADATA_FIELDS,
        "video.json",
        metadata_path,
    )

    audio_path = path.parent / "audio.mp3"
    image_manifest_path = path.parent / "images" / "image.json"
    _require_file(audio_path)
    _require_file(image_manifest_path)
    _validate_audio_metadata(path.parent / "audio.json")
    _validate_image_collection(path.parent / "images")

    size_bytes = data.get("size_bytes")
    if (
        isinstance(size_bytes, bool)
        or not isinstance(size_bytes, int)
        or size_bytes != path.stat().st_size
    ):
        raise ValidationError(
            f"video.json size_bytes does not match video.mp4: {metadata_path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"video.json mock must be boolean: {metadata_path}")
    _validate_iso_timestamp(data.get("timestamp"), "video.json", metadata_path)

    for field, source_path in (
        ("audio_sha256", audio_path),
        ("image_manifest_sha256", image_manifest_path),
        ("video_sha256", path),
    ):
        _validate_file_hash(
            data.get(field),
            source_path,
            f"video.json {field}",
            metadata_path,
        )


def _validate_shorts_collection(path: Path) -> None:
    metadata_path = path / "shorts.json"
    data = _read_json_object(metadata_path)
    _require_exact_fields(
        data,
        SHORTS_METADATA_FIELDS,
        "shorts.json",
        metadata_path,
    )

    count = data.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
        raise ValidationError(
            f"shorts.json count must be a positive integer: {metadata_path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(f"shorts.json mock must be boolean: {metadata_path}")
    _validate_iso_timestamp(data.get("timestamp"), "shorts.json", metadata_path)

    video_path = path.parent / "video.mp4"
    _require_file(video_path)
    _validate_video_artifact(video_path)
    _validate_file_hash(
        data.get("video_sha256"),
        video_path,
        "shorts.json video_sha256",
        metadata_path,
    )

    manifest = data.get("files")
    if not isinstance(manifest, list) or len(manifest) != count:
        raise ValidationError(
            f"shorts.json files must match count: {metadata_path}"
        )
    manifest_names: list[str] = []
    for entry in manifest:
        if not isinstance(entry, dict):
            raise ValidationError(
                f"shorts.json file entries must be objects: {metadata_path}"
            )
        _require_exact_fields(
            entry,
            COLLECTION_FILE_FIELDS,
            "shorts.json file entry",
            metadata_path,
        )
        name = entry.get("name")
        if (
            not isinstance(name, str)
            or not name.strip()
            or Path(name).name != name
        ):
            raise ValidationError(
                f"shorts.json file name must be a basename: {metadata_path}"
            )
        short_path = path / name
        _require_file(short_path)
        size_bytes = entry.get("size_bytes")
        if (
            isinstance(size_bytes, bool)
            or not isinstance(size_bytes, int)
            or size_bytes != short_path.stat().st_size
        ):
            raise ValidationError(
                f"shorts.json size_bytes does not match {name}: {metadata_path}"
            )
        _validate_file_hash(
            entry.get("sha256"),
            short_path,
            f"shorts.json sha256 for {name}",
            metadata_path,
        )
        manifest_names.append(name)

    if len(manifest_names) != len(set(manifest_names)):
        raise ValidationError(f"shorts.json file names must be unique: {metadata_path}")
    spec = ARTIFACTS_BY_KEY[SHORTS_DIR]
    actual_names = {
        file_path.name
        for pattern in spec.patterns
        for file_path in path.glob(pattern)
        if file_path.is_file()
    }
    if set(manifest_names) != actual_names:
        raise ValidationError(
            f"shorts.json files do not match shorts collection: {metadata_path}"
        )


def _validate_markdown_artifact(path: Path) -> None:
    script_path = path.parent / "script.txt"
    _require_file(script_path)
    _validate_script_validation(path.parent / "script_validation.json")
    script = script_path.read_text(encoding="utf-8").strip()
    expected = build_markdown(path.parent.name, script)
    actual = path.read_text(encoding="utf-8")
    if actual != expected:
        raise ValidationError(
            f"script.md does not match current script.txt: {path}"
        )


def _validate_pdf_artifact(path: Path) -> None:
    metadata_path = path.parent / "script.pdf.json"
    data = _read_json_object(metadata_path)
    _require_exact_fields(
        data,
        PDF_METADATA_FIELDS,
        "script.pdf.json",
        metadata_path,
    )

    script_path = path.parent / "script.txt"
    markdown_path = path.parent / "script.md"
    _require_file(script_path)
    _require_file(markdown_path)
    _validate_markdown_artifact(markdown_path)
    if not path.read_bytes().startswith(b"%PDF-"):
        raise ValidationError(f"script.pdf has no PDF signature: {path}")

    size_bytes = data.get("size_bytes")
    if (
        isinstance(size_bytes, bool)
        or not isinstance(size_bytes, int)
        or size_bytes != path.stat().st_size
    ):
        raise ValidationError(
            f"script.pdf.json size_bytes does not match script.pdf: {metadata_path}"
        )
    lines = [
        line.strip()
        for line in script_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    line_count = data.get("line_count")
    if (
        isinstance(line_count, bool)
        or not isinstance(line_count, int)
        or line_count != len(lines)
    ):
        raise ValidationError(
            f"script.pdf.json line_count does not match script.txt: {metadata_path}"
        )
    if not isinstance(data.get("mock"), bool):
        raise ValidationError(
            f"script.pdf.json mock must be boolean: {metadata_path}"
        )
    _validate_iso_timestamp(
        data.get("timestamp"),
        "script.pdf.json",
        metadata_path,
    )

    for field, source_path in (
        ("script_sha256", script_path),
        ("markdown_sha256", markdown_path),
        ("pdf_sha256", path),
    ):
        _validate_file_hash(
            data.get(field),
            source_path,
            f"script.pdf.json {field}",
            metadata_path,
        )


def _validate_claims(path: Path) -> None:
    data = _read_json(path)
    if not isinstance(data, list):
        raise ValidationError(f"claims.json must contain a list: {path}")

    claim_ids: list[str] = []
    for item in data:
        if not isinstance(item, dict):
            raise ValidationError(f"claims.json entries must be objects: {path}")
        _require_exact_fields(
            item,
            CLAIM_FIELDS,
            "claims.json entry",
            path,
            optional_fields=frozenset({"claim_class"}),
        )
        claim_id = item.get("id")
        claim_text = item.get("text")
        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValidationError(f"claims.json entry missing id: {path}")
        if not isinstance(claim_text, str) or not claim_text.strip():
            raise ValidationError(f"claims.json entry missing text: {path}")
        for field in ("reason", "priority", "search_query"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(
                    f"claims.json entry missing {field}: {path}"
                )
        for field in (
            "detected_entities",
            "detected_numbers",
            "detected_dates",
        ):
            value = item.get(field)
            if not isinstance(value, list) or not all(
                isinstance(entry, str) for entry in value
            ):
                raise ValidationError(
                    f"claims.json {field} must be a list of strings: {path}"
                )
        claim_class = item.get("claim_class", "factual")
        if claim_class not in {"factual", "opinion", "creative"}:
            raise ValidationError(
                f"claims.json claim_class is invalid: {path}"
            )
        if item.get("language") not in {"en", "ru", "uk", "mixed", "und"}:
            raise ValidationError(f"claims.json language is invalid: {path}")
        language_confidence = item.get("language_confidence")
        if (
            isinstance(language_confidence, bool)
            or not isinstance(language_confidence, (int, float))
            or not 0 <= language_confidence <= 1
        ):
            raise ValidationError(
                f"claims.json language_confidence must be between 0 and 1: {path}"
            )
        claim_ids.append(claim_id)

    if len(claim_ids) != len(set(claim_ids)):
        raise ValidationError(f"claims.json ids must be unique: {path}")


def _validate_script_fact_report(path: Path) -> None:
    data = _read_json_object(path)
    _require_exact_fields(data, FACT_REPORT_FIELDS, "script_fact_report.json", path)
    if data.get("schema_version") != FACT_REPORT_SCHEMA_VERSION:
        raise ValidationError(
            "script_fact_report.json uses an unsupported schema version: "
            f"{path}"
        )
    topic = data.get("topic")
    if not isinstance(topic, str) or not topic.strip():
        raise ValidationError(f"script_fact_report.json missing topic: {path}")
    status = data.get("status")
    if status not in {"passed", "requires_review", "failed"}:
        raise ValidationError(
            f"script_fact_report.json invalid status '{status}': {path}"
        )
    if data.get("verification_scope") != "offline_local_sources":
        raise ValidationError(
            f"script_fact_report.json must declare offline_local_sources scope: {path}"
        )
    if data.get("internet_verification_performed") is not False:
        raise ValidationError(
            f"script_fact_report.json must declare internet verification false: {path}"
        )
    evidence_count = data.get("evidence_count")
    if (
        isinstance(evidence_count, bool)
        or not isinstance(evidence_count, int)
        or evidence_count < 0
    ):
        raise ValidationError(
            "script_fact_report.json evidence_count must be a non-negative "
            f"integer: {path}"
        )
    evidence_source_types = data.get("evidence_source_types")
    if not isinstance(evidence_source_types, list) or not all(
        isinstance(item, str) and item.strip()
        for item in evidence_source_types
    ):
        raise ValidationError(
            "script_fact_report.json evidence_source_types must be a list of "
            f"strings: {path}"
        )
    if len(evidence_source_types) != len(set(evidence_source_types)):
        raise ValidationError(
            f"script_fact_report.json evidence_source_types must be unique: {path}"
        )
    results = data.get("results")
    if not isinstance(results, list):
        raise ValidationError(f"script_fact_report.json results must be a list: {path}")

    count_fields = (
        "claims_checked",
        "supported",
        "insufficient",
        "contradicted",
        "not_checkable",
    )
    for field in count_fields:
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValidationError(
                f"script_fact_report.json {field} must be a non-negative integer: {path}"
            )

    verdicts = ("supported", "insufficient", "contradicted", "not_checkable")
    actual_counts = {verdict: 0 for verdict in verdicts}
    evidence_sources: dict[str, tuple[str, str, str | None]] = {}
    for item in results:
        if not isinstance(item, dict):
            raise ValidationError(
                f"script_fact_report.json results must contain objects: {path}"
            )
        _require_exact_fields(
            item,
            FACT_RESULT_FIELDS,
            "script_fact_report.json result",
            path,
        )
        verdict = item.get("verdict")
        if verdict not in verdicts:
            raise ValidationError(
                f"script_fact_report.json invalid verdict '{verdict}': {path}"
            )
        actual_counts[verdict] += 1
        support_type = item.get("support_type")
        if support_type is not None and support_type not in SUPPORT_TYPES:
            raise ValidationError(
                "script_fact_report.json result support_type is invalid: "
                f"{path}"
            )
        contradiction_state = item.get("contradiction_state")
        if contradiction_state is not None and contradiction_state not in {
            "none",
            "detected",
        }:
            raise ValidationError(
                "script_fact_report.json result contradiction_state is "
                f"invalid: {path}"
            )
        if contradiction_state == "detected" and verdict != "contradicted":
            raise ValidationError(
                "script_fact_report.json detected contradiction must use the "
                f"contradicted verdict: {path}"
            )
        for field in ("claim_id", "claim", "reason"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(
                    f"script_fact_report.json result missing {field}: {path}"
                )
        confidence = item.get("confidence")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            raise ValidationError(
                "script_fact_report.json result confidence must be between "
                f"0 and 1: {path}"
            )
        if item.get("claim_language") not in {
            "en",
            "ru",
            "uk",
            "mixed",
            "und",
        }:
            raise ValidationError(
                f"script_fact_report.json claim language is invalid: {path}"
            )
        if item.get("matcher_version") != MATCHER_VERSION:
            raise ValidationError(
                f"script_fact_report.json matcher version is unsupported: {path}"
            )
        confidence_components = item.get("confidence_components")
        if not isinstance(confidence_components, dict) or not all(
            isinstance(key, str)
            and not isinstance(value, bool)
            and isinstance(value, (int, float))
            and 0 <= value <= 1
            for key, value in confidence_components.items()
        ):
            raise ValidationError(
                "script_fact_report.json confidence_components is invalid: "
                f"{path}"
            )
        evidence_items = item.get("evidence")
        if not isinstance(evidence_items, list):
            raise ValidationError(
                f"script_fact_report.json result evidence must be a list: {path}"
            )
        if verdict in {"supported", "contradicted"} and not evidence_items:
            raise ValidationError(
                "script_fact_report.json checked verdict requires evidence: "
                f"{path}"
            )
        _validate_report_evidence(
            evidence_items,
            evidence_source_types,
            evidence_sources,
            path,
        )
        _validate_evidence_matches(item, path)

    if len(evidence_sources) > evidence_count:
        raise ValidationError(
            "script_fact_report.json references more evidence sources than "
            f"evidence_count: {path}"
        )

    if data["claims_checked"] != len(results):
        raise ValidationError(
            f"script_fact_report.json claims_checked does not match results: {path}"
        )
    for verdict, actual in actual_counts.items():
        if data[verdict] != actual:
            raise ValidationError(
                f"script_fact_report.json {verdict} count does not match results: {path}"
            )

    warnings = data.get("warnings")
    errors = data.get("errors")
    limitations = data.get("limitations")
    if not isinstance(limitations, list) or not all(
        isinstance(item, str) and item.strip() for item in limitations
    ):
        raise ValidationError(
            "script_fact_report.json limitations must be a list of strings: "
            f"{path}"
        )
    if not isinstance(warnings, list) or not all(
        isinstance(item, str) and item.strip() for item in warnings
    ):
        raise ValidationError(
            f"script_fact_report.json warnings must be a list of strings: {path}"
        )
    if not isinstance(errors, list) or not all(
        isinstance(item, str) and item.strip() for item in errors
    ):
        raise ValidationError(
            f"script_fact_report.json errors must be a list of strings: {path}"
        )

    expected_status = derive_fact_report_status(
        claims_checked=data["claims_checked"],
        evidence_count=evidence_count,
        contradicted=data["contradicted"],
        insufficient=data["insufficient"],
        not_checkable=data["not_checkable"],
        extraction_suspicious=bool(
            data.get("extraction_metrics", {}).get("suspicious")
        ),
        warnings=warnings,
        errors=errors,
    )
    if status != expected_status:
        raise ValidationError(
            "script_fact_report.json status does not match report outcomes: "
            f"expected {expected_status}, got {status}: {path}"
        )
    _validate_script_hash(data, path, "script_fact_report.json")
    _validate_fact_report_metadata(data, path)
    _validate_report_claims(results, path)


def _validate_evidence_matches(item: dict, report_path: Path) -> None:
    matches = item.get("evidence_matches")
    if not isinstance(matches, list):
        raise ValidationError(
            f"script_fact_report.json evidence_matches must be a list: {report_path}"
        )
    if item.get("verdict") in {"supported", "contradicted"} and not matches:
        raise ValidationError(
            "script_fact_report.json checked verdict requires an exact source "
            f"span: {report_path}"
        )
    for match in matches:
        if not isinstance(match, dict):
            raise ValidationError(
                f"script_fact_report.json evidence match must be an object: {report_path}"
            )
        _require_exact_fields(
            match,
            EVIDENCE_MATCH_FIELDS,
            "script_fact_report.json evidence match",
            report_path,
        )
        evidence = match.get("evidence")
        span = match.get("source_span")
        coverage = match.get("coverage")
        if not isinstance(evidence, dict) or not isinstance(span, dict):
            raise ValidationError(
                f"script_fact_report.json source span is invalid: {report_path}"
            )
        _require_exact_fields(
            span,
            SOURCE_SPAN_FIELDS,
            "script_fact_report.json source span",
            report_path,
        )
        if (
            span.get("source_id") != evidence.get("source_id")
            or span.get("text") != evidence.get("snippet")
        ):
            raise ValidationError(
                "script_fact_report.json source span must match evidence: "
                f"{report_path}"
            )
        start = span.get("start_char")
        end = span.get("end_char")
        if (
            isinstance(start, bool)
            or not isinstance(start, int)
            or isinstance(end, bool)
            or not isinstance(end, int)
            or start < 0
            or end <= start
            or end - start != len(span["text"])
        ):
            raise ValidationError(
                f"script_fact_report.json source span offsets are invalid: {report_path}"
            )
        if not isinstance(coverage, dict):
            raise ValidationError(
                f"script_fact_report.json evidence coverage is invalid: {report_path}"
            )
        _require_exact_fields(
            coverage,
            COVERAGE_FIELDS,
            "script_fact_report.json evidence coverage",
            report_path,
        )
        for field in (
            "claim_token_count",
            "source_token_count",
            "overlap_token_count",
        ):
            value = coverage.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValidationError(
                    f"script_fact_report.json {field} is invalid: {report_path}"
                )
        for field in ("meaningful_token_coverage", "source_span_coverage"):
            value = coverage.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not 0 <= value <= 1
            ):
                raise ValidationError(
                    f"script_fact_report.json {field} is invalid: {report_path}"
                )
        shared = coverage.get("shared_meaningful_tokens")
        signals = match.get("contradiction_signals")
        if not isinstance(shared, list) or not all(isinstance(value, str) for value in shared):
            raise ValidationError(
                f"script_fact_report.json shared tokens are invalid: {report_path}"
            )
        if not isinstance(signals, list) or not all(isinstance(value, str) for value in signals):
            raise ValidationError(
                f"script_fact_report.json contradiction signals are invalid: {report_path}"
            )
        support_score = match.get("support_score")
        if (
            isinstance(support_score, bool)
            or not isinstance(support_score, (int, float))
            or not 0 <= support_score <= 1
        ):
            raise ValidationError(
                f"script_fact_report.json support score is invalid: {report_path}"
            )


def _validate_fact_report_metadata(data: dict, path: Path) -> None:
    if data.get("matcher_version") != MATCHER_VERSION:
        raise ValidationError(
            f"script_fact_report.json matcher version is unsupported: {path}"
        )
    for field in ("tokenizer_version", "language", "artifact_kind", "artifact_id"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(
                f"script_fact_report.json {field} must be non-empty: {path}"
            )
    if data.get("freshness_status") != "current":
        raise ValidationError(
            f"script_fact_report.json freshness status must be current: {path}"
        )
    if data.get("content_sha256") != data.get("script_sha256"):
        raise ValidationError(
            f"script_fact_report.json content hash mismatch: {path}"
        )
    revision_id = data.get("revision_id")
    if revision_id is not None and (
        not isinstance(revision_id, str) or not revision_id.strip()
    ):
        raise ValidationError(
            f"script_fact_report.json revision_id is invalid: {path}"
        )
    extraction = data.get("extraction_metrics")
    if not isinstance(extraction, dict) or not isinstance(
        extraction.get("suspicious"),
        bool,
    ):
        raise ValidationError(
            f"script_fact_report.json extraction metrics are invalid: {path}"
        )
    blockers = data.get("blockers")
    if not isinstance(blockers, list):
        raise ValidationError(
            f"script_fact_report.json blockers must be a list: {path}"
        )
    for blocker in blockers:
        if not isinstance(blocker, dict) or set(blocker) != {
            "code",
            "severity",
            "message",
            "claim_id",
        }:
            raise ValidationError(
                f"script_fact_report.json blocker is invalid: {path}"
            )
        for field in ("code", "severity", "message"):
            if not isinstance(blocker.get(field), str) or not blocker[field].strip():
                raise ValidationError(
                    f"script_fact_report.json blocker {field} is invalid: {path}"
                )


def _validate_report_evidence(
    evidence_items: list,
    source_types: list[str],
    known_sources: dict[str, tuple[str, str, str | None]],
    report_path: Path,
) -> None:
    result_source_ids: set[str] = set()
    for evidence in evidence_items:
        if not isinstance(evidence, dict):
            raise ValidationError(
                "script_fact_report.json evidence entries must be objects: "
                f"{report_path}"
            )
        _require_exact_fields(
            evidence,
            EVIDENCE_FIELDS,
            "script_fact_report.json evidence",
            report_path,
            optional_fields=EVIDENCE_OPTIONAL_FIELDS,
        )
        for field in ("source_id", "source_type", "title", "snippet"):
            value = evidence.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(
                    "script_fact_report.json evidence missing "
                    f"{field}: {report_path}"
                )

        source_id = evidence["source_id"]
        source_type = evidence["source_type"]
        if source_type not in source_types:
            raise ValidationError(
                "script_fact_report.json evidence source_type is not declared: "
                f"{report_path}"
            )
        path_value = evidence.get("path")
        if path_value is not None and (
            not isinstance(path_value, str) or not path_value.strip()
        ):
            raise ValidationError(
                "script_fact_report.json evidence path must be null or a "
                f"non-empty string: {report_path}"
            )
        score = evidence.get("score")
        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not 0 <= score <= 1
        ):
            raise ValidationError(
                "script_fact_report.json evidence score must be between 0 "
                f"and 1: {report_path}"
            )
        for field in ("source_date", "author", "url"):
            value = evidence.get(field)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValidationError(
                    "script_fact_report.json evidence "
                    f"{field} must be null or a non-empty string: {report_path}"
                )
        trust = evidence.get("trust")
        if trust is not None and trust not in {"unknown", "low", "medium", "high"}:
            raise ValidationError(
                "script_fact_report.json evidence trust is invalid: "
                f"{report_path}"
            )
        chunk_index = evidence.get("chunk_index")
        if chunk_index is not None and (
            isinstance(chunk_index, bool)
            or not isinstance(chunk_index, int)
            or chunk_index < 0
        ):
            raise ValidationError(
                "script_fact_report.json evidence chunk_index must be null or "
                f"a non-negative integer: {report_path}"
            )
        source_excerpt = evidence.get("source_excerpt")
        if source_excerpt is not None and source_excerpt != evidence["snippet"]:
            raise ValidationError(
                "script_fact_report.json evidence source_excerpt must match "
                f"snippet: {report_path}"
            )
        if source_id in result_source_ids:
            raise ValidationError(
                "script_fact_report.json result evidence source_ids must be "
                f"unique: {report_path}"
            )
        result_source_ids.add(source_id)

        metadata = (
            source_type,
            evidence["title"],
            path_value,
        )
        existing = known_sources.setdefault(source_id, metadata)
        if existing != metadata:
            raise ValidationError(
                "script_fact_report.json evidence source metadata is "
                f"inconsistent: {report_path}"
            )


def _validate_report_claims(results: list[dict], report_path: Path) -> None:
    claims_path = report_path.parent / "claims.json"
    _validate_claims(claims_path)
    claims = _read_json(claims_path)
    expected = [(item["id"], item["text"]) for item in claims]
    actual = [(item["claim_id"], item["claim"]) for item in results]
    if actual != expected:
        raise ValidationError(
            "script_fact_report.json results do not match claims.json order: "
            f"{report_path}"
        )


def _validate_script_hash(data: dict, artifact_path: Path, label: str) -> None:
    expected_hash = data.get("script_sha256")
    if not is_sha256(expected_hash):
        raise ValidationError(f"{label} missing valid script_sha256: {artifact_path}")

    script_path = artifact_path.parent / "script.txt"
    _require_file(script_path)
    actual_hash = calculate_script_sha256(script_path)
    if expected_hash != actual_hash:
        raise ValidationError(
            f"{label} does not match current script.txt: {artifact_path}"
        )


def _validate_file_hash(
    expected_hash: object,
    source_path: Path,
    label: str,
    artifact_path: Path,
) -> None:
    if not is_sha256(expected_hash):
        raise ValidationError(f"{label} must be a SHA-256 value: {artifact_path}")
    if expected_hash != calculate_file_sha256(source_path):
        raise ValidationError(f"{label} does not match source file: {artifact_path}")


def _validate_iso_timestamp(value: object, label: str, path: Path) -> None:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} timestamp must be ISO-8601: {path}") from exc
    if parsed.tzinfo is None:
        raise ValidationError(f"{label} timestamp must include timezone: {path}")


def _decode_structured_document(path: Path, label: str, factory):
    try:
        return factory(_read_json_object(path))
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"{label} artifact has invalid field types: {path}: {exc}"
        ) from exc


def _read_json_object(path: Path) -> dict[str, Any]:
    data = _read_json(path)
    if not isinstance(data, dict):
        raise ValidationError(f"JSON artifact must contain an object: {path}")
    return data


def _require_exact_fields(
    data: dict,
    expected_fields: frozenset[str],
    label: str,
    path: Path,
    *,
    optional_fields: frozenset[str] = frozenset(),
) -> None:
    actual_fields = set(data)
    missing = sorted(expected_fields - actual_fields)
    if missing:
        raise ValidationError(f"{label} missing fields {missing}: {path}")
    unknown = sorted(actual_fields - expected_fields - optional_fields)
    if unknown:
        raise ValidationError(f"{label} has unknown fields {unknown}: {path}")


def _read_json(path: Path) -> Any:
    _require_file(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON artifact {path}: {exc}") from exc
