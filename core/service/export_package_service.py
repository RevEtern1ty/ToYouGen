from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.infrastructure.storage.atomic import atomic_publish_directory
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.pipeline.artifacts.artifacts import (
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
    SUBTITLES_PATH,
    THUMBNAIL_PATH,
    VIDEO_PATH,
    artifact_path,
)
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.validation import ValidationError


PACKAGE_FORMAT = "toyougen-export-package"
PACKAGE_VERSION = 1
EXPORT_PROFILES = ("text", "youtube")
PUBLISH_CHECKLIST_PATH = "PUBLISH_CHECKLIST.md"


def validate_artifact(artifact_key: str, path: Path) -> None:
    from core.pipeline.artifacts.validation import validate_artifact as real_validate_artifact

    real_validate_artifact(artifact_key, path)


@dataclass(frozen=True)
class ExportItem:
    key: str
    label: str
    package_path: str
    required: bool
    artifact_key: str | None = None
    source_path: str | None = None
    kind: str = "file"


TEXT_PROFILE_ITEMS = (
    ExportItem(SCRIPT_PATH, "Final script", "script.txt", True, SCRIPT_PATH),
    ExportItem(
        SCRIPT_VALIDATION_PATH,
        "Script validation",
        "quality/script_validation.json",
        True,
        SCRIPT_VALIDATION_PATH,
    ),
    ExportItem(
        SCRIPT_FACT_REPORT_PATH,
        "Script fact report",
        "quality/script_fact_report.json",
        True,
        SCRIPT_FACT_REPORT_PATH,
    ),
    ExportItem(CLAIMS_PATH, "Claims", "quality/claims.json", True, CLAIMS_PATH),
    ExportItem(FACTS_PATH, "Local facts", "sources/facts.yaml", False, FACTS_PATH),
    ExportItem(OUTLINE_PATH, "Outline", "structured/outline.json", False, OUTLINE_PATH),
    ExportItem(SCENES_PATH, "Scenes", "structured/scenes.json", False, SCENES_PATH),
    ExportItem(
        SCENE_SCRIPTS_PATH,
        "Scene scripts",
        "structured/scene_scripts.json",
        False,
        SCENE_SCRIPTS_PATH,
    ),
    ExportItem(MARKDOWN_PATH, "Markdown script", "documents/script.md", False, MARKDOWN_PATH),
    ExportItem(PDF_PATH, "PDF script", "documents/script.pdf", False, PDF_PATH),
)

YOUTUBE_PROFILE_ITEMS = (
    ExportItem(SCRIPT_PATH, "Final script", "script.txt", True, SCRIPT_PATH),
    ExportItem(
        SCRIPT_VALIDATION_PATH,
        "Script validation",
        "quality/script_validation.json",
        True,
        SCRIPT_VALIDATION_PATH,
    ),
    ExportItem(
        SCRIPT_FACT_REPORT_PATH,
        "Script fact report",
        "quality/script_fact_report.json",
        True,
        SCRIPT_FACT_REPORT_PATH,
    ),
    ExportItem(VIDEO_PATH, "Final video", "video/video.mp4", True, VIDEO_PATH),
    ExportItem(METADATA_PATH, "YouTube metadata", "youtube/metadata.json", True, METADATA_PATH),
    ExportItem(
        SUBTITLES_PATH,
        "Subtitles",
        "youtube/subtitles.srt",
        True,
        SUBTITLES_PATH,
    ),
    ExportItem(
        THUMBNAIL_PATH,
        "Thumbnail",
        "youtube/thumbnail.jpg",
        False,
        THUMBNAIL_PATH,
    ),
    ExportItem(AUDIO_PATH, "Audio", "audio/audio.mp3", False, AUDIO_PATH),
    ExportItem(AUDIO_META_PATH, "Audio metadata", "audio/audio.json", False, AUDIO_META_PATH),
    ExportItem(
        IMAGES_DIR,
        "Images",
        "visuals/images",
        False,
        IMAGES_DIR,
        kind="directory",
    ),
    ExportItem(
        SHORTS_DIR,
        "Shorts",
        "shorts",
        False,
        SHORTS_DIR,
        kind="directory",
    ),
    ExportItem(CLAIMS_PATH, "Claims", "quality/claims.json", False, CLAIMS_PATH),
)

PROFILE_ITEMS = {
    "text": TEXT_PROFILE_ITEMS,
    "youtube": YOUTUBE_PROFILE_ITEMS,
}


def inspect_export_readiness(
    topic: str,
    *,
    profile: str,
) -> dict[str, Any]:
    topic = _validate_topic(topic)
    profile = _validate_profile(profile)
    output_topic_dir = ensure_within_root(OUTPUT_DIR / topic, OUTPUT_DIR)
    output_issue = _output_issue(output_topic_dir)

    items = [_inspect_item(output_topic_dir, item) for item in PROFILE_ITEMS[profile]]
    required_missing = _required_missing(items)
    handoff = _build_publish_handoff(
        topic,
        profile,
        publishable=not required_missing,
        required_missing=required_missing,
        items=items,
    )
    return {
        "ok": not required_missing,
        "topic": topic,
        "profile": profile,
        "output": str(output_topic_dir),
        "output_exists": output_topic_dir.exists(),
        "output_is_directory": output_topic_dir.is_dir(),
        "output_issue": output_issue,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "publishable": not required_missing,
        "summary": _item_summary(items),
        "required_missing": _required_missing_payload(required_missing),
        "handoff": handoff,
        "items": items,
    }


def build_export_package(
    topic: str,
    *,
    profile: str,
    destination: str,
    overwrite: bool = False,
) -> dict[str, Any]:
    topic = _validate_topic(topic)
    profile = _validate_profile(profile)
    output_topic_dir = ensure_within_root(OUTPUT_DIR / topic, OUTPUT_DIR)
    destination_path = _resolve_destination(destination)

    if not output_topic_dir.exists() or not output_topic_dir.is_dir():
        raise ValidationError(f"Topic output folder not found: {output_topic_dir}")
    if destination_path.exists() and not overwrite:
        raise ValidationError(f"Export package already exists: {destination_path} (use --yes)")

    readiness = inspect_export_readiness(topic, profile=profile)
    items = readiness["items"]
    required_missing = _required_missing(items)
    handoff = _build_publish_handoff(
        topic,
        profile,
        publishable=not required_missing,
        required_missing=required_missing,
        items=items,
    )
    manifest = {
        "format": PACKAGE_FORMAT,
        "version": PACKAGE_VERSION,
        "topic": topic,
        "profile": profile,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "publishable": not required_missing,
        "summary": _item_summary(items),
        "required_missing": _required_missing_payload(required_missing),
        "checklist_path": PUBLISH_CHECKLIST_PATH,
        "handoff": handoff,
        "items": items,
    }

    def build(staging_dir: Path) -> None:
        for item in items:
            if item["status"] != "complete":
                continue
            source = Path(item["source"])
            target = ensure_within_root(staging_dir / item["package_path"], staging_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            if item["kind"] == "directory":
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)

        (staging_dir / "export_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (staging_dir / PUBLISH_CHECKLIST_PATH).write_text(
            _format_publish_checklist_markdown(manifest),
            encoding="utf-8",
        )

    atomic_publish_directory(destination_path, build)
    return {
        "ok": not required_missing,
        "topic": topic,
        "profile": profile,
        "path": str(destination_path),
        "manifest_path": str(destination_path / "export_manifest.json"),
        "checklist_path": str(destination_path / PUBLISH_CHECKLIST_PATH),
        "publishable": not required_missing,
        "summary": manifest["summary"],
        "required_missing": manifest["required_missing"],
        "handoff": manifest["handoff"],
        "items": items,
    }


def format_export_package_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Export package | topic={report['topic']} | profile={report['profile']}",
        f"Path: {report['path']}",
        f"Publishable: {report['publishable']}",
        _format_summary_line(report),
        f"Manifest: {report['manifest_path']}",
        f"Checklist: {report['checklist_path']}",
        "",
        "Items:",
    ]
    for item in report["items"]:
        required = "required" if item["required"] else "optional"
        reason = f" | {item['reason']}" if item.get("reason") else ""
        lines.append(f"- {item['status']:<10} {required:<8} {item['key']} -> {item['package_path']}{reason}")
    if report["required_missing"]:
        lines.append("")
        lines.append("Missing required:")
        for item in report["required_missing"]:
            reason = f" | {item['reason']}" if item.get("reason") else ""
            lines.append(f"- {item['key']}: {item['status']}{reason}")
    lines.extend(_format_handoff_lines(report))
    return lines


def format_export_readiness_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Export readiness | topic={report['topic']} | profile={report['profile']}",
        f"Output: {report['output']}",
        f"Publishable: {report['publishable']}",
        _format_summary_line(report),
        "",
        "Items:",
    ]
    for item in report["items"]:
        required = "required" if item["required"] else "optional"
        reason = f" | {item['reason']}" if item.get("reason") else ""
        lines.append(f"- {item['status']:<10} {required:<8} {item['key']} -> {item['package_path']}{reason}")
    if report["required_missing"]:
        lines.append("")
        lines.append("Missing required:")
        for item in report["required_missing"]:
            reason = f" | {item['reason']}" if item.get("reason") else ""
            lines.append(f"- {item['key']}: {item['status']}{reason}")
    if report.get("output_issue"):
        lines.append("")
        lines.append(f"Output issue: {report['output_issue']}")
    lines.extend(_format_handoff_lines(report))
    return lines


def _format_handoff_lines(report: dict[str, Any]) -> list[str]:
    handoff = report.get("handoff") or {}
    checklist = handoff.get("checklist") or []
    if not checklist:
        return []

    lines = [
        "",
        "Publish handoff:",
        f"Ready for upload: {handoff.get('ready_for_upload') is True}",
        f"Operator sign-off required: {handoff.get('operator_signoff_required') is True}",
    ]
    thumbnail = handoff.get("thumbnail_policy") or {}
    if thumbnail:
        lines.append(
            "Thumbnail policy: "
            f"{thumbnail.get('mode', 'unknown')} | {thumbnail.get('status', 'unknown')}"
        )
    lines.append("Checklist:")
    for item in checklist:
        required = "required" if item.get("required") else "optional"
        lines.append(
            f"- {item.get('status', 'unknown'):<16} {required:<8} "
            f"{item.get('label', item.get('id', 'item'))}"
        )
    return lines


def _required_missing(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        item
        for item in items
        if item["required"] and item["status"] != "complete"
    ]


def _required_missing_payload(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "key": item["key"],
            "label": item["label"],
            "status": item["status"],
            "reason": item.get("reason") or "",
        }
        for item in items
    ]


def _build_publish_handoff(
    topic: str,
    profile: str,
    *,
    publishable: bool,
    required_missing: list[dict[str, Any]],
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    missing_keys = {item["key"] for item in required_missing}
    item_by_key = {item["key"]: item for item in items}
    checklist = _text_handoff_checklist(
        publishable=publishable,
        missing_keys=missing_keys,
        item_by_key=item_by_key,
    )
    thumbnail_policy = {
        "mode": "not_applicable",
        "status": "not_required",
        "instructions": "",
    }

    if profile == "youtube":
        thumbnail_policy = _youtube_thumbnail_policy(item_by_key)
        checklist = _youtube_handoff_checklist(
            publishable=publishable,
            missing_keys=missing_keys,
            item_by_key=item_by_key,
        )

    return {
        "topic": topic,
        "profile": profile,
        "ready_for_upload": publishable,
        "operator_signoff_required": True,
        "thumbnail_policy": thumbnail_policy,
        "checklist": checklist,
    }


def _text_handoff_checklist(
    *,
    publishable: bool,
    missing_keys: set[str],
    item_by_key: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        _handoff_item(
            "review_script",
            "Review exported script text",
            publishable,
            "Open script.txt and approve the final wording.",
            package_path=_package_path_for(item_by_key, SCRIPT_PATH),
        ),
        _handoff_item(
            "review_quality",
            "Review validation and fact-check reports",
            SCRIPT_VALIDATION_PATH not in missing_keys
            and SCRIPT_FACT_REPORT_PATH not in missing_keys,
            "Open quality/script_validation.json and quality/script_fact_report.json.",
            package_path="quality/",
        ),
        _handoff_item(
            "archive_package",
            "Archive package after operator sign-off",
            publishable,
            "Keep the export_manifest.json and this checklist with the delivered package.",
            package_path="export_manifest.json",
        ),
    ]


def _youtube_handoff_checklist(
    *,
    publishable: bool,
    missing_keys: set[str],
    item_by_key: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        _handoff_item(
            "verify_video",
            "Verify final MP4 playback",
            VIDEO_PATH not in missing_keys,
            "Open video/video.mp4 and check the full playback before upload.",
            package_path=_package_path_for(item_by_key, VIDEO_PATH),
        ),
        _handoff_item(
            "verify_metadata",
            "Review YouTube metadata",
            METADATA_PATH not in missing_keys,
            "Open youtube/metadata.json and review title, description, and tags.",
            package_path=_package_path_for(item_by_key, METADATA_PATH),
        ),
        _handoff_item(
            "verify_subtitles",
            "Verify subtitle sync",
            SUBTITLES_PATH not in missing_keys,
            "Load youtube/subtitles.srt during upload and spot-check timing.",
            package_path=_package_path_for(item_by_key, SUBTITLES_PATH),
        ),
        _youtube_thumbnail_checklist_item(item_by_key),
        _handoff_item(
            "operator_signoff",
            "Operator upload sign-off",
            publishable,
            "Confirm video, metadata, subtitles, and thumbnail before upload.",
            package_path=PUBLISH_CHECKLIST_PATH,
            status_if_ready="pending_operator",
        ),
    ]


def _youtube_thumbnail_policy(
    item_by_key: dict[str, dict[str, Any]],
) -> dict[str, str]:
    item = item_by_key.get(THUMBNAIL_PATH) or {}
    if item.get("status") == "complete":
        package_path = str(item.get("package_path") or "youtube/thumbnail.jpg")
        return {
            "mode": "artifact",
            "status": "ready",
            "package_path": package_path,
            "instructions": (
                f"Attach {package_path} as the YouTube thumbnail during upload."
            ),
        }
    return {
        "mode": "manual_required",
        "status": "missing",
        "package_path": "",
        "instructions": (
            "Attach a thumbnail before publishing. Use `artifact thumbnail "
            "<topic> --file <relative image path>` to include it in the package, "
            "or document an external thumbnail path in the operator notes."
        ),
    }


def _youtube_thumbnail_checklist_item(
    item_by_key: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    item = item_by_key.get(THUMBNAIL_PATH) or {}
    if item.get("status") == "complete":
        return _handoff_item(
            "attach_thumbnail",
            "Attach packaged thumbnail",
            True,
            "Attach youtube/thumbnail.jpg during upload and confirm it renders correctly.",
            package_path=str(item.get("package_path") or "youtube/thumbnail.jpg"),
            status_if_ready="pending_operator",
        )
    return {
        "id": "prepare_thumbnail",
        "label": "Prepare thumbnail",
        "required": True,
        "status": "manual_required",
        "package_path": "",
        "instructions": (
            "Attach a thumbnail before publishing. Import one with `artifact "
            "thumbnail <topic> --file <relative image path>` or document an "
            "external thumbnail path in the operator notes."
        ),
    }


def _handoff_item(
    item_id: str,
    label: str,
    ready: bool,
    instructions: str,
    *,
    package_path: str = "",
    required: bool = True,
    status_if_ready: str = "pending_operator",
) -> dict[str, Any]:
    return {
        "id": item_id,
        "label": label,
        "required": required,
        "status": status_if_ready if ready else "blocked",
        "package_path": package_path,
        "instructions": instructions,
    }


def _package_path_for(
    item_by_key: dict[str, dict[str, Any]],
    key: str,
) -> str:
    return str(item_by_key.get(key, {}).get("package_path") or "")


def _format_publish_checklist_markdown(manifest: dict[str, Any]) -> str:
    handoff = manifest["handoff"]
    lines = [
        f"# ToYouGen Publish Checklist: {manifest['topic']}",
        "",
        f"- Profile: {manifest['profile']}",
        f"- Publishable: {manifest['publishable']}",
        f"- Ready for upload: {handoff['ready_for_upload']}",
        f"- Operator sign-off required: {handoff['operator_signoff_required']}",
        "",
    ]
    thumbnail = handoff.get("thumbnail_policy") or {}
    if thumbnail:
        lines.extend(
            [
                "## Thumbnail Policy",
                "",
                f"- Mode: {thumbnail.get('mode', 'unknown')}",
                f"- Status: {thumbnail.get('status', 'unknown')}",
            ]
        )
        if thumbnail.get("instructions"):
            lines.append(f"- Instructions: {thumbnail['instructions']}")
        lines.append("")

    lines.extend(["## Checklist", ""])
    for item in handoff.get("checklist", []):
        lines.append(f"- [{_checkbox(item)}] {item.get('label', item.get('id', 'item'))}")
        lines.append(f"  - Status: {item.get('status', 'unknown')}")
        lines.append(f"  - Required: {item.get('required') is True}")
        if item.get("package_path"):
            lines.append(f"  - Package path: {item['package_path']}")
        if item.get("instructions"):
            lines.append(f"  - Instructions: {item['instructions']}")

    lines.extend(
        [
            "",
            "## Manifest",
            "",
            "Keep this checklist together with export_manifest.json.",
            "",
        ]
    )
    return "\n".join(lines)


def _checkbox(item: dict[str, Any]) -> str:
    return "x" if item.get("status") == "ready" else " "


def _item_summary(items: list[dict[str, Any]]) -> dict[str, int]:
    required_items = [item for item in items if item["required"]]
    optional_items = [item for item in items if not item["required"]]
    return {
        "total": len(items),
        "complete": _count_status(items, "complete"),
        "missing": _count_status(items, "missing"),
        "incomplete": _count_status(items, "incomplete"),
        "required_total": len(required_items),
        "required_complete": _count_status(required_items, "complete"),
        "required_missing": _count_status(required_items, "missing"),
        "required_incomplete": _count_status(required_items, "incomplete"),
        "optional_total": len(optional_items),
        "optional_complete": _count_status(optional_items, "complete"),
        "optional_missing": _count_status(optional_items, "missing"),
        "optional_incomplete": _count_status(optional_items, "incomplete"),
    }


def _count_status(items: list[dict[str, Any]], status: str) -> int:
    return sum(1 for item in items if item["status"] == status)


def _format_summary_line(report: dict[str, Any]) -> str:
    summary = report.get("summary") or _item_summary(report["items"])
    return (
        "Required complete: "
        f"{summary['required_complete']}/{summary['required_total']} | "
        "Optional complete: "
        f"{summary['optional_complete']}/{summary['optional_total']}"
    )


def _output_issue(output_topic_dir: Path) -> str:
    if not output_topic_dir.exists():
        return f"Topic output folder not found: {output_topic_dir}"
    if not output_topic_dir.is_dir():
        return f"Topic output path is not a folder: {output_topic_dir}"
    return ""


def _inspect_item(output_topic_dir: Path, item: ExportItem) -> dict[str, Any]:
    source = output_topic_dir / (item.source_path or artifact_path(item.artifact_key or item.key))
    payload: dict[str, Any] = {
        "key": item.key,
        "label": item.label,
        "required": item.required,
        "kind": item.kind,
        "source": str(source),
        "package_path": item.package_path,
        "status": "missing",
        "reason": "",
    }

    if not source.exists():
        payload["reason"] = f"source does not exist: {source}"
        return payload
    if item.kind == "file" and not source.is_file():
        payload["status"] = "incomplete"
        payload["reason"] = f"source is not a file: {source}"
        return payload
    if item.kind == "directory" and not source.is_dir():
        payload["status"] = "incomplete"
        payload["reason"] = f"source is not a directory: {source}"
        return payload

    try:
        if item.artifact_key:
            validate_artifact(item.artifact_key, source)
        elif item.kind == "file" and source.stat().st_size <= 0:
            raise ValidationError(f"file is empty: {source}")
    except Exception as exc:
        payload["status"] = "incomplete"
        payload["reason"] = str(exc)
        return payload

    payload["status"] = "complete"
    if item.kind == "file":
        payload["size_bytes"] = source.stat().st_size
        payload["sha256"] = calculate_file_sha256(source)
    else:
        files = sorted(path for path in source.rglob("*") if path.is_file())
        payload["file_count"] = len(files)
        payload["size_bytes"] = sum(path.stat().st_size for path in files)
    return payload


def _validate_topic(topic: str) -> str:
    normalized = str(topic or "").strip()
    if not normalized:
        raise ValidationError("Topic name is empty")
    if not normalized.replace("_", "").replace("-", "").isalnum():
        raise ValidationError("Invalid topic name")
    return normalized


def _validate_profile(profile: str) -> str:
    normalized = str(profile or "").strip()
    if normalized not in EXPORT_PROFILES:
        raise ValidationError("Export profile must be one of: " + ", ".join(EXPORT_PROFILES))
    return normalized


def _resolve_destination(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise ValidationError("Destination directory is required")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValidationError("Use a relative destination inside the project workspace.")
    if any(part == ".." for part in candidate.parts):
        raise ValidationError("Destination must not contain '..'.")
    return ensure_within_root(Path.cwd() / candidate, Path.cwd())
