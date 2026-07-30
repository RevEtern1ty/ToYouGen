from __future__ import annotations

from dataclasses import asdict, dataclass, field


def derive_fact_report_status(
    *,
    claims_checked: int,
    evidence_count: int,
    contradicted: int,
    not_checkable: int,
    warnings: list[str],
    errors: list[str],
) -> str:
    if errors:
        return "failed"

    coverage_warning = (
        claims_checked == 0
        or evidence_count == 0
        or contradicted > 0
        or (
            claims_checked > 0
            and not_checkable / claims_checked > 0.5
        )
    )
    return "warning" if warnings or coverage_warning else "passed"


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

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Evidence:
    source_id: str
    source_type: str
    title: str
    path: str | None
    snippet: str
    score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ClaimCheckResult:
    claim_id: str
    claim: str
    verdict: str
    confidence: float
    evidence: list[Evidence] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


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
    uncertain: int
    contradicted: int
    not_checkable: int
    results: list[ClaimCheckResult] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
