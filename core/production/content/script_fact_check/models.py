from __future__ import annotations

from dataclasses import asdict, dataclass, field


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
    claims_checked: int
    supported: int
    uncertain: int
    contradicted: int
    not_checkable: int
    results: list[ClaimCheckResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
