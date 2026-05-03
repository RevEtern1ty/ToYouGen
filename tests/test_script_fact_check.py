from core.production.content.script_fact_check.claim_extractor import extract_claims
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
from core.production.content.script_fact_check.models import Evidence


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
