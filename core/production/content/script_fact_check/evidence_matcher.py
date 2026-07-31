from __future__ import annotations

import re
from dataclasses import replace

from core.production.content.script_fact_check.models import (
    Claim,
    ClaimCheckResult,
    Evidence,
)

SUPPORTED_THRESHOLD = 0.45
UNCERTAIN_THRESHOLD = 0.20

STOPWORDS = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "also",
    "am",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "between",
    "both",
    "but",
    "by",
    "can",
    "did",
    "do",
    "does",
    "doing",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "has",
    "have",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "him",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "itself",
    "just",
    "more",
    "most",
    "no",
    "nor",
    "not",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "our",
    "out",
    "over",
    "own",
    "same",
    "she",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "will",
    "with",
    "you",
    "your",
}
TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")
NUMERIC_VALUE_RE = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?!\w)"
)


def match_claim_to_evidence(
    claim: Claim,
    evidence_items: list[Evidence],
) -> ClaimCheckResult:
    """
    Compare a claim against local evidence using simple token overlap.
    """

    if claim.claim_class in {"opinion", "creative"}:
        return ClaimCheckResult(
            claim_id=claim.id,
            claim=claim.text,
            verdict="not_checkable",
            confidence=1.0,
            evidence=[],
            reason=(
                "Statement is classified as non-factual "
                f"{claim.claim_class} content."
            ),
            support_type=claim.claim_class,
        )

    if not evidence_items:
        return ClaimCheckResult(
            claim_id=claim.id,
            claim=claim.text,
            verdict="not_checkable",
            confidence=0.0,
            evidence=[],
            reason="No local evidence sources were available.",
            support_type="unsupported",
        )

    claim_tokens = _tokens(claim.text)
    if not claim_tokens:
        return ClaimCheckResult(
            claim_id=claim.id,
            claim=claim.text,
            verdict="not_checkable",
            confidence=0.0,
            evidence=[],
            reason="Claim has too few checkable terms for offline matching.",
            support_type="unsupported",
        )

    scored = [
        replace(item, score=_score(claim_tokens, _tokens(item.snippet)))
        for item in evidence_items
    ]
    scored.sort(key=lambda item: (-item.score, item.source_id))

    top_evidence = scored[:3]
    best_score = top_evidence[0].score if top_evidence else 0.0
    contradiction = (
        _numeric_contradiction(claim, top_evidence[0])
        if top_evidence and best_score >= SUPPORTED_THRESHOLD
        else None
    )

    if contradiction:
        verdict = "contradicted"
        reason = contradiction
        support_type = "contradicted"
        contradiction_state = "detected"
    elif best_score >= SUPPORTED_THRESHOLD:
        verdict = "supported"
        reason = "Best local evidence has strong token overlap with the claim."
        support_type = "direct"
        contradiction_state = "none"
    elif best_score >= UNCERTAIN_THRESHOLD:
        verdict = "uncertain"
        reason = "Some local evidence overlaps, but coverage is not strong enough."
        support_type = "partial"
        contradiction_state = "none"
    else:
        verdict = "not_checkable"
        reason = "No local evidence had enough token overlap to cover the claim."
        support_type = "unsupported"
        contradiction_state = "none"

    return ClaimCheckResult(
        claim_id=claim.id,
        claim=claim.text,
        verdict=verdict,
        confidence=round(best_score, 4),
        evidence=top_evidence,
        reason=reason,
        support_type=support_type,
        contradiction_state=contradiction_state,
    )


def _tokens(text: str) -> set[str]:
    tokens = set()

    for token in TOKEN_RE.findall(text.lower()):
        if len(token) <= 1:
            continue
        if token in STOPWORDS:
            continue
        tokens.add(token)

    return tokens


def _score(claim_tokens: set[str], evidence_tokens: set[str]) -> float:
    if not claim_tokens or not evidence_tokens:
        return 0.0

    overlap = claim_tokens & evidence_tokens
    if not overlap:
        return 0.0

    coverage = len(overlap) / len(claim_tokens)
    jaccard = len(overlap) / len(claim_tokens | evidence_tokens)
    return round((coverage * 0.75) + (jaccard * 0.25), 4)


def _numeric_contradiction(claim: Claim, evidence: Evidence) -> str | None:
    claim_values = _numeric_values(claim.text)
    evidence_values = _numeric_values(evidence.snippet)
    if not claim_values or not evidence_values:
        return None
    if claim_values & evidence_values:
        return None
    if not claim.detected_entities:
        return None

    evidence_tokens = _tokens(evidence.snippet)
    entity_match = any(
        _tokens(entity) & evidence_tokens
        for entity in claim.detected_entities
    )
    if not entity_match:
        return None

    return (
        "Best local evidence refers to the same named subject but contains "
        f"conflicting numeric/date values: claim={sorted(claim_values)}, "
        f"evidence={sorted(evidence_values)}."
    )


def _numeric_values(text: str) -> set[str]:
    return {
        value.replace(",", "").lower()
        for value in NUMERIC_VALUE_RE.findall(text or "")
    }
