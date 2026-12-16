"""Define claims, supporting passages and the results of evidence checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


FACT_REPORT_SCHEMA_VERSION = 2
MATCHER_VERSION = "deterministic-multilingual/2"

EVIDENCE_VERDICTS = frozenset(
    {"supported", "contradicted", "insufficient", "not_checkable"}
)
SUPPORT_TYPES = frozenset(
    {
        "direct",
        "insufficient",
        "unsupported",
        "contradicted",
        "opinion",
        "creative",
    }
)


def derive_fact_report_status(
    *,
    claims_checked: int,
    evidence_count: int,
    contradicted: int,
    insufficient: int = 0,
    not_checkable: int,
    extraction_suspicious: bool = False,
    warnings: list[str],
    errors: list[str],
) -> str:
    if errors or contradicted or extraction_suspicious:
        return "failed"
    if claims_checked == 0 or evidence_count == 0 or insufficient:
        return "requires_review"
    if claims_checked and not_checkable / claims_checked > 0.5:
        return "requires_review"
    return "requires_review" if warnings else "passed"


@dataclass
class Claim:
    id: str
    text: str
    reason: str
    priority: str
    search_query: str
    detected_entities: list[str] = field(default_factory=list)
    detected_numbers: list[str] = field(default_factory=list)
    detected_dates: list[str] = field(default_factory=list)
    claim_class: str = "factual"
    language: str = "und"
    language_confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Evidence:
    source_id: str
    source_type: str
    title: str
    path: str | None
    snippet: str
    score: float = 0.0
    source_date: str | None = None
    author: str | None = None
    url: str | None = None
    trust: str = "unknown"
    chunk_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "source_excerpt": self.snippet,
        }


@dataclass(frozen=True)
class SourceSpan:
    source_id: str
    start_char: int
    end_char: int
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvidenceCoverage:
    claim_token_count: int
    source_token_count: int
    overlap_token_count: int
    meaningful_token_coverage: float
    source_span_coverage: float
    shared_meaningful_tokens: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "shared_meaningful_tokens": list(self.shared_meaningful_tokens),
        }


@dataclass(frozen=True)
class EvidenceMatch:
    evidence: Evidence
    source_span: SourceSpan
    coverage: EvidenceCoverage
    support_score: float
    contradiction_signals: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence": self.evidence.to_dict(),
            "source_span": self.source_span.to_dict(),
            "coverage": self.coverage.to_dict(),
            "support_score": self.support_score,
            "contradiction_signals": list(self.contradiction_signals),
        }


@dataclass(frozen=True)
class FactCheckBlocker:
    code: str
    severity: str
    message: str
    claim_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClaimCheckResult:
    claim_id: str
    claim: str
    verdict: str
    confidence: float
    evidence: list[Evidence] = field(default_factory=list)
    reason: str = ""
    support_type: str = "insufficient"
    contradiction_state: str = "none"
    claim_language: str = "und"
    matcher_version: str = MATCHER_VERSION
    evidence_matches: list[EvidenceMatch] = field(default_factory=list)
    confidence_components: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "claim": self.claim,
            "verdict": self.verdict,
            "confidence": self.confidence,
            "evidence": [item.to_dict() for item in self.evidence],
            "reason": self.reason,
            "support_type": self.support_type,
            "contradiction_state": self.contradiction_state,
            "claim_language": self.claim_language,
            "matcher_version": self.matcher_version,
            "evidence_matches": [item.to_dict() for item in self.evidence_matches],
            "confidence_components": dict(self.confidence_components),
        }


@dataclass
class FactCheckReport:
    status: str
    topic: str
    script_sha256: str
    verification_scope: str
    internet_verification_performed: bool
    evidence_count: int
    evidence_source_types: list[str]
    claims_checked: int
    supported: int
    insufficient: int
    contradicted: int
    not_checkable: int
    results: list[ClaimCheckResult] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    blockers: list[FactCheckBlocker] = field(default_factory=list)
    schema_version: int = FACT_REPORT_SCHEMA_VERSION
    matcher_version: str = MATCHER_VERSION
    tokenizer_version: str = ""
    language: str = "und"
    extraction_metrics: dict[str, Any] = field(default_factory=dict)
    freshness_status: str = "current"
    artifact_kind: str = "final_script"
    artifact_id: str = "final_script"
    revision_id: str | None = None
    content_sha256: str | None = None

    @property
    def uncertain(self) -> int:
        """Compatibility alias for readers migrating from schema version 1."""

        return self.insufficient

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "results": [item.to_dict() for item in self.results],
            "blockers": [item.to_dict() for item in self.blockers],
        }
