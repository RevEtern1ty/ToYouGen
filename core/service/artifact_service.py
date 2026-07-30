from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, ensure_within_root
from core.pipeline.artifacts.artifacts import (
    ARTIFACT_SPECS,
    THUMBNAIL_PATH,
    artifact_path,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.registry.step_registry import build_pipeline_steps
from core.production.content.script_integrity import calculate_file_sha256
from core.pipeline.result import read_pipeline_product
from exceptions.validation import ValidationError


def build_artifact_tree(product: str = DEFAULT_PRODUCT) -> dict[str, Any]:
    """Return the declared step/artifact contract for a product."""

    spec_by_key = {spec.key: spec for spec in ARTIFACT_SPECS}
    steps = []
    for step in build_pipeline_steps(product):
        steps.append(
            {
                "name": step.name,
                "requires": list(step.requires),
                "produces": [
                    _spec_payload(spec_by_key[key])
                    for key in step.produces
                    if key in spec_by_key
                ],
                "depends_on": list(step.depends_on),
            }
        )

    return {
        "product": product,
        "steps": steps,
    }


def build_artifact_inventory(
    topic: str,
    *,
    product: str | None = None,
) -> dict[str, Any]:
    """Return the current on-disk artifact status for a topic."""

    from core.application.topic.validation import resolve_topic_path, validate_topic_id

    topic = validate_topic_id(topic)
    output_topic_dir = resolve_topic_path(OUTPUT_DIR, topic)
    resolved_product = product or read_pipeline_product(output_topic_dir)
    pipeline_result = _read_pipeline_result(output_topic_dir)
    freshness = _build_freshness(topic, output_topic_dir, pipeline_result)
    relevant_keys = {
        key
        for step in build_pipeline_steps(resolved_product)
        for key in step.produces
    }
    if resolved_product in {"video", "all"}:
        relevant_keys.add(THUMBNAIL_PATH)

    artifacts = []
    for spec in ARTIFACT_SPECS:
        if spec.key not in relevant_keys:
            continue
        path = output_topic_dir / spec.path
        status, reason = _artifact_status(spec.key, path)
        fresh = status == "complete" and (
            spec.producer is None or freshness["provenance_matches"]
        )
        artifacts.append(
            {
                **_spec_payload(spec),
                "absolute_path": str(path),
                "status": status,
                "reason": reason,
                "fresh": fresh,
                "stale": (
                    status == "complete"
                    and spec.producer is not None
                    and not freshness["provenance_matches"]
                ),
            }
        )

    return {
        "topic": topic,
        "product": resolved_product,
        "output_dir": str(output_topic_dir),
        "pipeline_result": pipeline_result,
        "freshness": freshness,
        "artifacts": artifacts,
    }


def build_stale_artifact_report(
    topic: str,
    *,
    product: str | None = None,
) -> dict[str, Any]:
    inventory = build_artifact_inventory(topic, product=product)
    stale = [
        artifact
        for artifact in inventory["artifacts"]
        if artifact["status"] == "complete" and artifact["stale"]
    ]
    incomplete = [
        artifact
        for artifact in inventory["artifacts"]
        if artifact["status"] == "incomplete"
    ]
    missing = [
        artifact
        for artifact in inventory["artifacts"]
        if artifact["status"] == "missing"
    ]

    return {
        "topic": inventory["topic"],
        "product": inventory["product"],
        "freshness": inventory["freshness"],
        "stale": stale,
        "incomplete": incomplete,
        "missing": missing,
    }


def format_artifact_inventory(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Artifact inventory | topic={report['topic']} | product={report['product']}",
        f"Output: {report['output_dir']}",
        f"Provenance matches: {report['freshness']['provenance_matches']}",
        "Artifacts:",
    ]
    for item in report["artifacts"]:
        marker = _status_marker(item["status"], item["fresh"])
        lines.append(
            f"- {marker:<12} {item['key']:<25} {item['path']} "
            f"(producer={item['producer']})"
        )
        if item["reason"]:
            lines.append(f"  reason: {item['reason']}")
    return lines


def format_artifact_tree(report: dict[str, Any]) -> list[str]:
    lines = [f"Artifact tree | product={report['product']}"]
    for step in report["steps"]:
        lines.append(f"- {step['name']}")
        if step["requires"]:
            lines.append(f"  requires: {', '.join(step['requires'])}")
        if step["depends_on"]:
            lines.append(f"  depends_on: {', '.join(step['depends_on'])}")
        if step["produces"]:
            produced = ", ".join(
                f"{item['key']} -> {item['path']}" for item in step["produces"]
            )
            lines.append(f"  produces: {produced}")
    return lines


def format_stale_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"Artifact stale report | topic={report['topic']} | product={report['product']}",
        f"Provenance matches: {report['freshness']['provenance_matches']}",
    ]
    for section in ("stale", "incomplete", "missing"):
        items = report[section]
        lines.append(f"{section}: {len(items)}")
        for item in items:
            suffix = f" | {item['reason']}" if item.get("reason") else ""
            lines.append(f"- {item['key']} -> {item['path']}{suffix}")
    return lines


def attach_thumbnail_artifact(topic: str, source: str) -> dict[str, Any]:
    """Attach an operator-provided image as the canonical topic thumbnail."""

    from core.application.topic.validation import validate_topic_id

    topic = validate_topic_id(topic)
    source_path = _resolve_user_input_file(source)
    image_payload = _build_thumbnail_payload(source_path)
    output_topic_dir = ensure_within_root(OUTPUT_DIR / topic, OUTPUT_DIR)
    target = ensure_within_root(
        output_topic_dir / artifact_path(THUMBNAIL_PATH),
        output_topic_dir,
    )
    metadata_path = ensure_within_root(output_topic_dir / "thumbnail.json", output_topic_dir)
    source_hash = calculate_file_sha256(source_path)
    thumbnail_hash = hashlib.sha256(image_payload["bytes"]).hexdigest()
    metadata = {
        "topic": topic,
        "artifact_key": THUMBNAIL_PATH,
        "source": str(source_path),
        "source_format": image_payload["source_format"],
        "source_sha256": source_hash,
        "thumbnail_path": str(target),
        "thumbnail_sha256": thumbnail_hash,
        "width": image_payload["width"],
        "height": image_payload["height"],
        "size_bytes": len(image_payload["bytes"]),
        "warnings": _thumbnail_quality_warnings(
            image_payload["width"],
            image_payload["height"],
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    atomic_publish_files(
        {
            target: lambda temp_path: temp_path.write_bytes(image_payload["bytes"]),
            metadata_path: lambda temp_path: temp_path.write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False),
                encoding="utf-8",
            ),
        }
    )

    from core.pipeline.artifacts.validation import validate_artifact

    validate_artifact(THUMBNAIL_PATH, target)
    return {
        "topic": topic,
        "key": THUMBNAIL_PATH,
        "source": str(source_path),
        "path": str(target),
        "metadata_path": str(metadata_path),
        "metadata": metadata,
    }


def format_thumbnail_action(message: str, report: dict[str, Any]) -> list[str]:
    lines = [
        message,
        f"Topic: {report['topic']}",
        f"Artifact: {report['key']}",
        f"Path: {report['path']}",
        f"Metadata: {report['metadata_path']}",
        f"Source: {report['source']}",
    ]
    metadata = report.get("metadata") or {}
    if metadata:
        lines.append(
            "Image: "
            f"{metadata.get('width', 'unknown')}x{metadata.get('height', 'unknown')} "
            f"| sha256={metadata.get('thumbnail_sha256', 'unknown')}"
        )
        warnings = metadata.get("warnings") or []
        for warning in warnings:
            lines.append(f"Warning: {warning}")
    return lines


def _spec_payload(spec) -> dict[str, Any]:
    return {
        "key": spec.key,
        "path": spec.path,
        "producer": spec.producer or "operator",
        "kind": spec.kind,
        "patterns": list(spec.patterns),
    }


def _artifact_status(key: str, path: Path) -> tuple[str, str]:
    if not path.exists():
        return "missing", ""
    try:
        from core.pipeline.artifacts.validation import validate_artifact

        validate_artifact(key, path)
    except Exception as exc:
        return "incomplete", str(exc)
    return "complete", ""


def _read_pipeline_result(output_topic_dir: Path) -> dict[str, Any] | None:
    path = output_topic_dir / "pipeline_result.json"
    if not path.exists() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _build_freshness(
    topic: str,
    output_topic_dir: Path,
    pipeline_result: dict[str, Any] | None,
) -> dict[str, Any]:
    if not pipeline_result:
        return {
            "provenance_matches": False,
            "reason": "pipeline_result.json is missing or unreadable",
            "current_fingerprint": None,
            "previous_fingerprint": None,
        }

    provenance = pipeline_result.get("provenance")
    previous_fingerprint = (
        provenance.get("fingerprint") if isinstance(provenance, dict) else None
    )
    if not isinstance(previous_fingerprint, str) or not previous_fingerprint:
        return {
            "provenance_matches": False,
            "reason": "pipeline_result.json has no provenance fingerprint",
            "current_fingerprint": None,
            "previous_fingerprint": previous_fingerprint,
        }

    mode = pipeline_result.get("mode")
    product = pipeline_result.get("product")
    text_provider = pipeline_result.get("text_provider")
    if not all(isinstance(value, str) and value for value in (mode, product, text_provider)):
        return {
            "provenance_matches": False,
            "reason": "pipeline_result.json is missing mode/product/text_provider",
            "current_fingerprint": None,
            "previous_fingerprint": previous_fingerprint,
        }

    from core.application.config.generation_config_loader import load_generation_config
    from core.application.topic.validation import resolve_topic_path
    from core.pipeline.provenance import build_execution_provenance

    data_topic_dir = resolve_topic_path(DATA_DIR, topic)
    if not data_topic_dir.exists():
        return {
            "provenance_matches": False,
            "reason": f"topic data directory does not exist: {data_topic_dir}",
            "current_fingerprint": None,
            "previous_fingerprint": previous_fingerprint,
        }

    config = load_generation_config(data_topic_dir)
    current = build_execution_provenance(
        data_topic_dir,
        config,
        mode=mode,
        product=product,
        text_provider=text_provider,
    )
    current_fingerprint = current["fingerprint"]
    return {
        "provenance_matches": current_fingerprint == previous_fingerprint,
        "reason": "" if current_fingerprint == previous_fingerprint else "inputs/config/execution fingerprint changed",
        "current_fingerprint": current_fingerprint,
        "previous_fingerprint": previous_fingerprint,
        "mode": mode,
        "product": product,
        "text_provider": text_provider,
        "output_dir": str(output_topic_dir),
    }


def _status_marker(status: str, fresh: bool) -> str:
    if status == "complete" and fresh:
        return "current"
    if status == "complete":
        return "stale"
    return status


def _resolve_user_input_file(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise ValidationError("File path is required.")
    candidate = Path(raw)
    if candidate.is_absolute() or candidate.drive:
        raise ValidationError("Use a relative file path inside the project workspace.")
    if any(part == ".." for part in candidate.parts):
        raise ValidationError("File path must not contain '..'.")

    resolved = ensure_within_root(Path.cwd() / candidate, Path.cwd())
    if not resolved.exists() or not resolved.is_file():
        raise ValidationError(f"Artifact source file does not exist: {resolved}")
    return resolved


def _build_thumbnail_payload(source_path: Path) -> dict[str, Any]:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise ValidationError("Pillow is required to attach thumbnail images") from exc

    try:
        with Image.open(source_path) as image:
            image.load()
            source_format = image.format or "unknown"
            width, height = image.size
            if width <= 0 or height <= 0:
                raise ValidationError(f"Thumbnail source has invalid dimensions: {source_path}")
            if image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            ):
                background = Image.new("RGB", image.size, (255, 255, 255))
                alpha = image.convert("RGBA").getchannel("A")
                background.paste(image.convert("RGBA"), mask=alpha)
                converted = background
            else:
                converted = image.convert("RGB")
            buffer = BytesIO()
            converted.save(buffer, format="JPEG", quality=92, optimize=True)
    except ValidationError:
        raise
    except (OSError, UnidentifiedImageError) as exc:
        raise ValidationError(f"Thumbnail source is not a readable image: {source_path}") from exc

    return {
        "bytes": buffer.getvalue(),
        "source_format": source_format,
        "width": width,
        "height": height,
    }


def _thumbnail_quality_warnings(width: int, height: int) -> list[str]:
    warnings = []
    if width < 1280 or height < 720:
        warnings.append("Recommended YouTube thumbnail size is at least 1280x720.")
    ratio = width / height
    target_ratio = 16 / 9
    if abs(ratio - target_ratio) > 0.05:
        warnings.append("Recommended YouTube thumbnail aspect ratio is 16:9.")
    return warnings
