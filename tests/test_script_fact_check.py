"""Compare script claims with local evidence and inspect the resulting report."""

import core.production.content.script_fact_check.local_source_loader as source_loader
from core.production.content.script_fact_check.claim_extractor import extract_claims
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
from core.production.content.script_fact_check.fact_check_script import _build_report
from core.production.content.script_fact_check.models import (
    ClaimCheckResult,
    Evidence,
)


def test_extract_claims_prioritizes_date_entity_claims():
    script = (
        "Scene 1: In 1815, Napoleon Bonaparte lost the Battle of Waterloo. "
        "Scene 2: A calm introduction sets up the story. "
        "Napoleon was born in 1769 on Corsica."
    )

    claims = extract_claims(script)

    assert [claim.priority for claim in claims] == ["high", "high"]
    assert claims[0].id == "claim_001"
    assert "1815" in claims[0].detected_dates
    assert "Napoleon Bonaparte" in claims[0].detected_entities


def test_match_claim_to_local_evidence_supported():
    claim = extract_claims("Napoleon was born in 1769 on Corsica.")[0]
    evidence = [
        Evidence(
            source_id="facts_yaml:1",
            source_type="facts_yaml",
            title="facts.yaml #1",
            path=None,
            snippet="Napoleon Bonaparte was born on Corsica in 1769.",
            score=0.0,
        )
    ]

    result = match_claim_to_evidence(claim, evidence)

    assert result.verdict == "supported"
    assert result.confidence >= 0.45
    assert result.evidence[0].source_id == "facts_yaml:1"


def test_match_claim_to_conflicting_local_number_is_contradicted():
    claim = extract_claims("Napoleon Bonaparte was born in 1769 on Corsica.")[0]
    evidence = [
        Evidence(
            source_id="manual_source:1",
            source_type="manual_source",
            title="source.txt #1",
            path=None,
            snippet="Napoleon Bonaparte was born in 1768 on Corsica.",
            score=0.0,
        )
    ]

    result = match_claim_to_evidence(claim, evidence)

    assert result.verdict == "contradicted"
    assert "numeric_mismatch" in result.reason


def test_unrelated_numeric_evidence_is_not_called_contradiction():
    claim = extract_claims("Napoleon Bonaparte was born in 1769 on Corsica.")[0]
    evidence = [
        Evidence(
            source_id="manual_source:1",
            source_type="manual_source",
            title="source.txt #1",
            path=None,
            snippet="The Apollo 11 mission landed on the Moon in 1969.",
            score=0.0,
        )
    ]

    result = match_claim_to_evidence(claim, evidence)

    assert result.verdict == "insufficient"


def test_partial_local_overlap_is_insufficient():
    claim = extract_claims("Napoleon Bonaparte was born in 1769 on Corsica.")[0]
    evidence = [
        Evidence(
            source_id="manual_source:1",
            source_type="manual_source",
            title="source.txt #1",
            path=None,
            snippet="Napoleon Bonaparte commanded armies across Europe.",
            score=0.0,
        )
    ]

    result = match_claim_to_evidence(claim, evidence)

    assert result.verdict == "insufficient"
    assert 0 < result.confidence < 0.68


def test_claim_without_local_evidence_is_insufficient():
    claim = extract_claims("Napoleon Bonaparte was born in 1769 on Corsica.")[0]

    result = match_claim_to_evidence(claim, [])

    assert result.verdict == "insufficient"


def test_manual_sources_with_same_stem_have_unique_ids(tmp_path, monkeypatch):
    sources_dir = tmp_path / "data" / "demo" / "sources"
    sources_dir.mkdir(parents=True)
    (sources_dir / "report.md").write_text("Markdown evidence.", encoding="utf-8")
    (sources_dir / "report.txt").write_text("Text evidence.", encoding="utf-8")
    monkeypatch.setattr(source_loader, "DATA_DIR", tmp_path / "data")

    evidence = source_loader.load_local_sources("demo")

    assert {item.source_id for item in evidence} == {
        "manual_source:report.md:1",
        "manual_source:report.txt:1",
    }


def test_fact_report_status_reflects_clean_and_contradicted_results():
    supported = ClaimCheckResult(
        claim_id="claim_001",
        claim="Supported claim.",
        verdict="supported",
        confidence=0.8,
    )
    contradicted = ClaimCheckResult(
        claim_id="claim_001",
        claim="Contradicted claim.",
        verdict="contradicted",
        confidence=0.8,
    )

    clean_report = _build_report(
        topic="demo",
        script_sha256="0" * 64,
        claims_checked=1,
        results=[supported],
        evidence_count=1,
        evidence_source_types=["context"],
    )
    contradicted_report = _build_report(
        topic="demo",
        script_sha256="0" * 64,
        claims_checked=1,
        results=[contradicted],
        evidence_count=1,
        evidence_source_types=["context"],
    )

    assert clean_report.status == "passed"
    assert contradicted_report.status == "failed"
    assert contradicted_report.blockers
