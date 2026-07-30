from __future__ import annotations

from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.script_fact_check.claim_extractor import extract_claims
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
from core.production.content.script_fact_check.local_source_loader import load_local_sources
from core.production.content.script_fact_check.models import (
    FactCheckReport,
    derive_fact_report_status,
)
from core.production.content.script_fact_check.report_writer import (
    write_fact_artifacts,
)
from exceptions.validation import ValidationError

NOT_CHECKABLE_WARNING_RATIO = 0.5


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    """
    Build an offline fact coverage report for the generated script.
    """

    log(f"[FACT-CHECK] Checking generated script | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    context = context or {}

    script_path_value = artifacts.get("script_path")
    if not script_path_value:
        raise ValidationError("script_path artifact missing")

    script_path = Path(script_path_value)
    if not script_path.exists():
        raise ValidationError(f"script file not found: {script_path}")

    if not script_path.is_file():
        raise ValidationError(f"script_path is not a file: {script_path}")

    try:
        script_text = script_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValidationError(f"script file is not readable: {script_path}") from exc

    claims = extract_claims(script_text)
    output_dir = _context_path(context, "output_dir", OUTPUT_DIR)
    data_dir = _context_path(context, "data_dir", DATA_DIR)
    evidence_items = load_local_sources(
        topic,
        artifacts,
        data_dir=data_dir,
        output_dir=output_dir,
    )
    results = [
        match_claim_to_evidence(claim, evidence_items)
        for claim in claims
    ]

    report = _build_report(
        topic=topic,
        script_sha256=calculate_script_sha256(script_path),
        claims_checked=len(claims),
        results=results,
        evidence_count=len(evidence_items),
        evidence_source_types=sorted(
            {evidence.source_type for evidence in evidence_items}
        ),
    )

    topic_dir = output_dir / topic
    claims_path, report_path = write_fact_artifacts(topic_dir, claims, report)

    log(
        "[FACT-CHECK] Script report written | "
        f"Claims={len(claims)} | Status={report.status} | Path={report_path}"
    )

    return {
        "claims_path": str(claims_path),
        "script_fact_report_path": str(report_path),
    }


def _build_report(
    *,
    topic: str,
    script_sha256: str,
    claims_checked: int,
    results: list,
    evidence_count: int,
    evidence_source_types: list[str],
) -> FactCheckReport:
    supported = _count(results, "supported")
    uncertain = _count(results, "uncertain")
    contradicted = _count(results, "contradicted")
    not_checkable = _count(results, "not_checkable")

    warnings: list[str] = []

    if claims_checked == 0:
        warnings.append("No likely factual claims were found in script.txt.")

    if evidence_count == 0:
        warnings.append("No local evidence sources were available.")

    if claims_checked > 0:
        ratio = not_checkable / claims_checked
        if ratio > NOT_CHECKABLE_WARNING_RATIO:
            warnings.append(
                f"Many claims were not checkable from local sources: "
                f"{not_checkable}/{claims_checked}."
            )

    if contradicted:
        warnings.append(
            "Potential contradictions were found, but strict failure is not enabled."
        )

    errors: list[str] = []
    status = derive_fact_report_status(
        claims_checked=claims_checked,
        evidence_count=evidence_count,
        contradicted=contradicted,
        not_checkable=not_checkable,
        warnings=warnings,
        errors=errors,
    )

    return FactCheckReport(
        status=status,
        topic=topic,
        script_sha256=script_sha256,
        verification_scope="offline_local_sources",
        internet_verification_performed=False,
        evidence_count=evidence_count,
        evidence_source_types=evidence_source_types,
        claims_checked=claims_checked,
        supported=supported,
        uncertain=uncertain,
        contradicted=contradicted,
        not_checkable=not_checkable,
        results=results,
        limitations=[
            "Results measure consistency with local sources only; "
            "no internet verification was performed."
        ],
        warnings=warnings,
        errors=errors,
    )


def _count(results: list, verdict: str) -> int:
    return sum(1 for result in results if result.verdict == verdict)


def _context_path(context: dict, key: str, default: Path) -> Path:
    value = context.get(key)
    return Path(value) if value else default
