"""Compare script claims with evidence supplied by the operator."""

from core.production.content.script_fact_check.claim_extractor import extract_claims
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
from core.production.content.script_fact_check.fact_check_script import run
from core.production.content.script_fact_check.local_source_loader import load_local_sources
from core.production.content.script_fact_check.models import (
    Claim,
    ClaimCheckResult,
    Evidence,
    FactCheckReport,
)

__all__ = [
    "Claim",
    "ClaimCheckResult",
    "Evidence",
    "FactCheckReport",
    "extract_claims",
    "load_local_sources",
    "match_claim_to_evidence",
    "run",
]
