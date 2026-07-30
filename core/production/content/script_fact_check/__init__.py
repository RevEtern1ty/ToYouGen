from core.production.content.script_fact_check.claim_extractor import extract_claims
from core.production.content.script_fact_check.evidence_matcher import match_claim_to_evidence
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


def __getattr__(name: str):
    if name == "run":
        from core.production.content.script_fact_check.fact_check_script import run

        return run
    if name == "load_local_sources":
        from core.production.content.script_fact_check.local_source_loader import (
            load_local_sources,
        )

        return load_local_sources
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
