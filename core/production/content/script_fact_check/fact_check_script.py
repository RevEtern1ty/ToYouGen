"""Run the local evidence check and publish a script-specific report."""

from __future__ import annotations

from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.script_fact_check.claim_extractor import (
    extract_claims,
    extraction_coverage,
)
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
from core.production.content.script_fact_check.language import (
    TOKENIZER_VERSION,
    detect_language,
)
from core.production.content.script_fact_check.local_source_loader import load_local_sources
from core.production.content.script_fact_check.models import (
    MATCHER_VERSION,
    Claim,
    FactCheckBlocker,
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

    configured_language = context.get("language")
    claims = extract_claims(script_text, language=configured_language)
    evidence_items = load_local_sources(topic, artifacts)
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
        script_text=script_text,
        claims=claims,
        language=configured_language,
        revision_id=_optional_text(
            artifacts.get("final_script_revision_id")
            or artifacts.get("script_revision_id")
        ),
    )

    topic_dir = OUTPUT_DIR / topic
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
    script_text: str = "",
    claims: list[Claim] | None = None,
    language: str | None = None,
    revision_id: str | None = None,
) -> FactCheckReport:
    supported = _count(results, "supported")
    insufficient = _count(results, "insufficient")
    contradicted = _count(results, "contradicted")
    not_checkable = _count(results, "not_checkable")
    claims = claims or []
    metrics = extraction_coverage(script_text, claims) if script_text else {
        "word_count": 0,
        "sentence_count": 0,
        "claim_count": claims_checked,
        "claims_per_100_words": 0.0,
        "minimum_expected_claims": 0,
        "suspicious": False,
        "document_language": detect_language("", inherited=language).code,
        "language_confidence": 0.0,
    }
    document_language = metrics["document_language"]
    extraction_suspicious = bool(metrics["suspicious"])

    warnings: list[str] = []
    blockers: list[FactCheckBlocker] = []

    if claims_checked == 0:
        warnings.append("No likely factual claims were found in script.txt.")

    if evidence_count == 0:
        warnings.append("No local evidence sources were available.")

    if extraction_suspicious:
        blockers.append(
            FactCheckBlocker(
                code="FACT_EXTRACTION_SUSPICIOUS",
                severity="error",
                message=(
                    "Claim extraction coverage is implausibly low for the "
                    "amount of script text."
                ),
            )
        )

    if claims_checked > 0:
        unresolved = insufficient + not_checkable
        ratio = unresolved / claims_checked
        if ratio > NOT_CHECKABLE_WARNING_RATIO:
            warnings.append(
                "Many claims lack sufficient local verification: "
                f"{unresolved}/{claims_checked}."
            )

    if contradicted:
        blockers.append(
            FactCheckBlocker(
                code="FACT_CONTRADICTION",
                severity="error",
                message=f"Contradicted factual claims: {contradicted}.",
            )
        )
    if insufficient:
        blockers.append(
            FactCheckBlocker(
                code="FACT_EVIDENCE_INSUFFICIENT",
                severity="warning",
                message=f"Claims with insufficient evidence: {insufficient}.",
            )
        )

    errors: list[str] = []
    status = derive_fact_report_status(
        claims_checked=claims_checked,
        evidence_count=evidence_count,
        contradicted=contradicted,
        insufficient=insufficient,
        not_checkable=not_checkable,
        extraction_suspicious=extraction_suspicious,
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
        insufficient=insufficient,
        contradicted=contradicted,
        not_checkable=not_checkable,
        results=results,
        limitations=[
            "Results measure consistency with local sources only; "
            "no internet verification was performed."
        ],
        warnings=warnings,
        errors=errors,
        blockers=blockers,
        matcher_version=MATCHER_VERSION,
        tokenizer_version=TOKENIZER_VERSION,
        language=document_language,
        extraction_metrics=metrics,
        revision_id=revision_id,
        content_sha256=script_sha256,
    )


def _count(results: list, verdict: str) -> int:
    return sum(1 for result in results if result.verdict == verdict)


def _optional_text(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None
