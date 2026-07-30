from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import (
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    artifact_path,
)
from core.production.content.script_integrity import calculate_script_sha256


def build_quality_report(topic: str) -> dict[str, Any]:
    from core.application.topic.validation import resolve_topic_path, validate_topic_id

    topic = validate_topic_id(topic)
    output_topic_dir = resolve_topic_path(OUTPUT_DIR, topic)
    script_path = output_topic_dir / artifact_path(SCRIPT_PATH)
    validation_path = output_topic_dir / artifact_path(SCRIPT_VALIDATION_PATH)
    fact_report_path = output_topic_dir / artifact_path(SCRIPT_FACT_REPORT_PATH)

    script = _script_state(script_path)
    script_validation = _json_artifact_state(
        SCRIPT_VALIDATION_PATH,
        validation_path,
    )
    fact_report = _json_artifact_state(
        SCRIPT_FACT_REPORT_PATH,
        fact_report_path,
    )

    current_script_sha256 = script.get("sha256")
    validation_sha256 = _json_value(script_validation, "script_sha256")
    fact_report_sha256 = _json_value(fact_report, "script_sha256")
    fact_status = _json_value(fact_report, "status")

    script_validation["matches_current_script"] = (
        script_validation["status"] == "complete"
        and validation_sha256 == current_script_sha256
    )
    fact_report["matches_current_script"] = (
        fact_report["status"] == "complete"
        and fact_report_sha256 == current_script_sha256
    )

    passed = (
        script["status"] == "complete"
        and script_validation["matches_current_script"]
        and fact_report["matches_current_script"]
        and fact_status in {"passed", "warning"}
    )
    strict_passed = passed and fact_status == "passed"

    return {
        "topic": topic,
        "output_dir": str(output_topic_dir),
        "passed": passed,
        "strict_passed": strict_passed,
        "script": script,
        "script_validation": script_validation,
        "fact_report": {
            **fact_report,
            "summary": _fact_summary(fact_report.get("data")),
        },
    }


def format_quality_report(report: dict[str, Any]) -> list[str]:
    fact_summary = report["fact_report"]["summary"] or {}
    lines = [
        f"Quality report | topic={report['topic']}",
        f"Passed: {report['passed']}",
        f"Strict passed: {report['strict_passed']}",
        f"Script: {report['script']['status']}",
        (
            "Script validation: "
            f"{report['script_validation']['status']} | "
            f"matches_current_script={report['script_validation']['matches_current_script']}"
        ),
        (
            "Fact report: "
            f"{report['fact_report']['status']} | "
            f"matches_current_script={report['fact_report']['matches_current_script']}"
        ),
    ]
    if fact_summary:
        lines.append(
            "Fact-check: "
            f"status={fact_summary.get('status')} | "
            f"claims={fact_summary.get('claims_checked')} | "
            f"supported={fact_summary.get('supported')} | "
            f"uncertain={fact_summary.get('uncertain')} | "
            f"contradicted={fact_summary.get('contradicted')} | "
            f"not_checkable={fact_summary.get('not_checkable')}"
        )
        lines.append(
            "Scope: "
            f"{fact_summary.get('verification_scope')} | "
            f"internet={fact_summary.get('internet_verification_performed')}"
        )
    return lines


def _script_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "status": "missing", "sha256": None}
    try:
        from core.pipeline.artifacts.validation import validate_artifact

        validate_artifact(SCRIPT_PATH, path)
    except Exception as exc:
        return {
            "path": str(path),
            "status": "incomplete",
            "sha256": None,
            "reason": str(exc),
        }
    return {
        "path": str(path),
        "status": "complete",
        "sha256": calculate_script_sha256(path),
    }


def _json_artifact_state(key: str, path: Path) -> dict[str, Any]:
    data = None
    if path.exists() and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            data = None

    if not path.exists():
        return {"path": str(path), "status": "missing", "data": data}
    try:
        from core.pipeline.artifacts.validation import validate_artifact

        validate_artifact(key, path)
    except Exception as exc:
        return {
            "path": str(path),
            "status": "incomplete",
            "reason": str(exc),
            "data": data,
        }
    return {"path": str(path), "status": "complete", "data": data}


def _json_value(report: dict[str, Any], key: str) -> Any:
    data = report.get("data")
    return data.get(key) if isinstance(data, dict) else None


def _fact_summary(data: Any) -> dict[str, Any] | None:
    if not isinstance(data, dict):
        return None
    keys = (
        "status",
        "script_sha256",
        "verification_scope",
        "internet_verification_performed",
        "evidence_count",
        "claims_checked",
        "supported",
        "uncertain",
        "contradicted",
        "not_checkable",
        "warnings",
        "errors",
        "limitations",
    )
    return {key: data.get(key) for key in keys}
