"""Write the review report with the evidence behind each decision."""

from __future__ import annotations

import json
from pathlib import Path

from core.infrastructure.storage.atomic import atomic_publish_files, atomic_write_json
from core.production.content.script_fact_check.models import Claim, FactCheckReport


def write_claims(path: Path, claims: list[Claim]) -> Path:
    payload = [claim.to_dict() for claim in claims]
    return atomic_write_json(path, payload)


def write_fact_report(path: Path, report: FactCheckReport) -> Path:
    return atomic_write_json(path, report.to_dict())


def write_fact_artifacts(
    topic_dir: Path,
    claims: list[Claim],
    report: FactCheckReport,
) -> tuple[Path, Path]:
    claims_path = topic_dir / "claims.json"
    report_path = topic_dir / "script_fact_report.json"
    claims_payload = json.dumps(
        [claim.to_dict() for claim in claims],
        indent=2,
        ensure_ascii=False,
    )
    report_payload = json.dumps(
        report.to_dict(),
        indent=2,
        ensure_ascii=False,
    )
    atomic_publish_files(
        {
            claims_path: lambda path: path.write_text(
                claims_payload,
                encoding="utf-8",
            ),
            report_path: lambda path: path.write_text(
                report_payload,
                encoding="utf-8",
            ),
        }
    )
    return claims_path, report_path


def read_fact_report_summary(path_value: str | Path | None) -> dict | None:
    if not path_value:
        return None

    path = Path(path_value)
    if not path.exists() or not path.is_file():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None

    return {
        "schema_version": data.get("schema_version"),
        "status": data.get("status"),
        "script_sha256": data.get("script_sha256"),
        "verification_scope": data.get("verification_scope"),
        "internet_verification_performed": data.get(
            "internet_verification_performed"
        ),
        "evidence_count": data.get("evidence_count"),
        "evidence_source_types": data.get("evidence_source_types"),
        "claims_checked": data.get("claims_checked"),
        "supported": data.get("supported"),
        "insufficient": data.get("insufficient"),
        "contradicted": data.get("contradicted"),
        "not_checkable": data.get("not_checkable"),
        "warnings": data.get("warnings"),
        "errors": data.get("errors"),
        "limitations": data.get("limitations"),
        "blockers": data.get("blockers"),
        "matcher_version": data.get("matcher_version"),
        "tokenizer_version": data.get("tokenizer_version"),
        "language": data.get("language"),
        "extraction_metrics": data.get("extraction_metrics"),
        "freshness_status": data.get("freshness_status"),
    }
