"""Match claims to passages in the available local evidence."""

from __future__ import annotations

import re
from dataclasses import replace

from core.production.content.script_fact_check.language import (
    detect_language,
    normalize_text,
    tokenize,
)
from core.production.content.script_fact_check.models import (
    MATCHER_VERSION,
    Claim,
    ClaimCheckResult,
    Evidence,
    EvidenceCoverage,
    EvidenceMatch,
    SourceSpan,
)


MIN_MEANINGFUL_COVERAGE = 0.68
MIN_SOURCE_SPAN_COVERAGE = 0.30
MIN_SHARED_MEANINGFUL_TOKENS = 3
MIN_CONTRADICTION_RELEVANCE = 0.30

NUMERIC_VALUE_RE = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:[ ,.]\d{3})+|\d+)(?:[.,]\d+)?%?(?!\w)"
)
NEGATION_RE = re.compile(
    r"(?<!\w)(?:no|not|never|cannot|can't|didn't|wasn't|isn't|"
    r"\u043d\u0435|\u043d\u0435\u0442|\u043d\u0438\u043a\u043e\u0433\u0434\u0430|\u043d\u0435\u043b\u044c\u0437\u044f|\u043d\u0435\u043c\u043e\u0436\u043b\u0438\u0432\u043e|\u043d\u0435 \u043c\u043e\u0436\u043d\u0430|\u043d\u0456\u043a\u043e\u043b\u0438)(?!\w)",
    re.IGNORECASE,
)
CAUSE_CONNECTORS = (
    " caused ",
    " led to ",
    " resulted in ",
    " because ",
    " \u0432\u044b\u0437\u0432\u0430\u043b ",
    " \u0432\u044b\u0437\u0432\u0430\u043b\u0430 ",
    " \u0432\u044b\u0437\u0432\u0430\u043b\u043e ",
    " \u043f\u0440\u0438\u0432\u0435\u043b \u043a ",
    " \u043f\u0440\u0438\u0432\u0451\u043b \u043a ",
    " \u0441\u0442\u0430\u043b\u043e \u043f\u0440\u0438\u0447\u0438\u043d\u043e\u0439 ",
    " \u0441\u043f\u0440\u0438\u0447\u0438\u043d\u0438\u0432 ",
    " \u0441\u043f\u0440\u0438\u0447\u0438\u043d\u0438\u043b\u0430 ",
    " \u0441\u043f\u0440\u0438\u0447\u0438\u043d\u0438\u043b\u043e ",
    " \u043f\u0440\u0438\u0437\u0432\u0456\u0432 \u0434\u043e ",
    " \u043f\u0440\u0438\u0437\u0432\u0435\u043b\u0430 \u0434\u043e ",
)
OPPOSITION_GROUPS = (
    (
        frozenset({"possible", "can", "could", "\u043c\u043e\u0436", "\u043c\u043e\u0433", "\u043c\u043e\u0436\u043d", "\u0437\u0434\u0430\u0442\u043d"}),
        frozenset({"impossible", "cannot", "never", "\u043d\u0435\u043c\u043e\u0436\u043b\u0438\u0432", "\u043d\u0456\u043a\u043e\u043b\u0438", "\u043d\u0435\u043b\u044c\u0437\u044f"}),
    ),
    (
        frozenset({"won", "win", "victory", "\u043f\u043e\u0431\u0435\u0434", "\u0432\u044b\u0438\u0433\u0440", "\u043f\u0435\u0440\u0435\u043c\u043e\u0433"}),
        frozenset({"lost", "lose", "defeat", "\u043f\u0440\u043e\u0438\u0433\u0440", "\u043f\u0440\u043e\u0433\u0440", "\u043f\u043e\u0440\u0430\u0437\u043a"}),
    ),
    (
        frozenset({"increase", "increas", "rise", "higher", "\u0443\u0432\u0435\u043b\u0438\u0447", "\u0437\u0440\u043e\u0441\u0442", "\u043f\u0456\u0434\u0432\u0438\u0449"}),
        frozenset({"decrease", "decreas", "fall", "lower", "\u0443\u043c\u0435\u043d\u044c\u0448", "\u0437\u043d\u0438\u0436", "\u0441\u043a\u043e\u0440\u043e\u0447"}),
    ),
    (
        frozenset({"guilty", "convict", "\u0432\u0438\u043d\u043e\u0432", "\u0432\u0438\u043d\u043d", "\u0437\u0430\u0441\u0443\u0434"}),
        frozenset({"innocent", "acquit", "\u043d\u0435\u0432\u0438\u043d\u043e\u0432", "\u0432\u0438\u043f\u0440\u0430\u0432\u0434"}),
    ),
    (
        frozenset({"true", "confirmed", "prove", "\u0432\u0435\u0440\u043d", "\u0434\u043e\u043a\u0430\u0437", "\u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436"}),
        frozenset({"false", "refute", "\u043b\u043e\u0436\u043d", "\u043d\u0435\u0432\u0435\u0440\u043d", "\u0441\u043f\u0440\u043e\u0441\u0442"}),
    ),
    (
        frozenset({"all", "always", "every", "\u0432\u0441\u0435", "\u0432\u0441\u0435\u0433\u0434\u0430", "\u0443\u0441\u0456", "\u0437\u0430\u0432\u0436\u0434\u0438"}),
        frozenset({"some", "sometimes", "\u0447\u0430\u0441\u0442\u044c", "\u043d\u0435\u043a\u043e\u0442\u043e\u0440", "\u0434\u0435\u044f\u043a", "\u0456\u043d\u043e\u0434\u0456"}),
    ),
)
ANIMAL_TERMS = frozenset(
    {
        "animal",
        "animals",
        "mouse",
        "mice",
        "rat",
        "rats",
        "monkey",
        "macaque",
        "\u0436\u0438\u0432\u043e\u0442\u043d",
        "\u043c\u044b\u0448",
        "\u043a\u0440\u044b\u0441",
        "\u043c\u0430\u0432\u043f",
        "\u0442\u0432\u0430\u0440\u0438\u043d",
    }
)
HUMAN_TERMS = frozenset(
    {
        "human",
        "humans",
        "people",
        "patient",
        "patients",
        "person",
        "\u0447\u0435\u043b\u043e\u0432\u0435\u043a",
        "\u043b\u044e\u0434",
        "\u043f\u0430\u0446\u0438\u0435\u043d\u0442",
        "\u043b\u044e\u0434\u0438\u043d",
    }
)


def match_claim_to_evidence(
    claim: Claim,
    evidence_items: list[Evidence],
) -> ClaimCheckResult:
    """Match one factual claim to exact local source spans, failing closed."""

    if claim.claim_class in {"opinion", "creative"}:
        return ClaimCheckResult(
            claim_id=claim.id,
            claim=claim.text,
            verdict="not_checkable",
            confidence=1.0,
            reason=(
                "Statement is classified as non-factual "
                f"{claim.claim_class} content."
            ),
            support_type=claim.claim_class,
            claim_language=claim.language,
        )

    language = claim.language
    if language not in {"en", "ru", "uk"}:
        language = detect_language(claim.text).code
    claim_tokens = set(tokenize(claim.text, language=language))
    lexical_claim_tokens = {item for item in claim_tokens if not _is_numeric(item)}

    if not evidence_items:
        return _insufficient(
            claim,
            language,
            "No local evidence sources were available.",
        )
    if len(lexical_claim_tokens) < 2:
        return _insufficient(
            claim,
            language,
            "Claim has too few meaningful lexical terms for safe matching.",
        )

    matches = [
        _best_span_match(claim, evidence, language)
        for evidence in evidence_items
    ]
    matches = [item for item in matches if item is not None]
    matches.sort(
        key=lambda item: (
            -item.support_score,
            item.evidence.source_id,
            item.source_span.start_char,
        )
    )
    top_matches = matches[:3]
    if not top_matches:
        return _insufficient(
            claim,
            language,
            "No exact source span contained meaningful overlap with the claim.",
        )

    relevant_contradictions = [
        item
        for item in matches
        if item.contradiction_signals
        and item.coverage.meaningful_token_coverage >= MIN_CONTRADICTION_RELEVANCE
    ]
    if relevant_contradictions:
        best = relevant_contradictions[0]
        signals = ", ".join(best.contradiction_signals)
        return _result(
            claim,
            language,
            verdict="contradicted",
            support_type="contradicted",
            reason=f"Relevant local evidence contains contradiction signal(s): {signals}.",
            contradiction_state="detected",
            matches=[best, *[item for item in top_matches if item is not best]][:3],
        )

    best = top_matches[0]
    coverage = best.coverage
    numeric_safe = _numeric_support_is_safe(claim.text, best.source_span.text)
    shared = set(coverage.shared_meaningful_tokens)
    shared_lexical = {item for item in shared if not _is_numeric(item)}
    enough_shared = len(shared_lexical) >= min(
        MIN_SHARED_MEANINGFUL_TOKENS,
        len(lexical_claim_tokens),
    )
    anchor_only = _anchor_only_overlap(claim, shared_lexical)
    supported = (
        coverage.meaningful_token_coverage >= MIN_MEANINGFUL_COVERAGE
        and coverage.source_span_coverage >= MIN_SOURCE_SPAN_COVERAGE
        and enough_shared
        and numeric_safe
        and not anchor_only
        and bool(best.evidence.source_id)
        and bool(best.source_span.text)
    )
    if supported:
        return _result(
            claim,
            language,
            verdict="supported",
            support_type="direct",
            reason=(
                "An exact local source span meets meaningful-token and "
                "source-span coverage thresholds with no contradiction."
            ),
            contradiction_state="none",
            matches=top_matches,
        )

    failed_conditions: list[str] = []
    if coverage.meaningful_token_coverage < MIN_MEANINGFUL_COVERAGE:
        failed_conditions.append("meaningful-token coverage")
    if coverage.source_span_coverage < MIN_SOURCE_SPAN_COVERAGE:
        failed_conditions.append("source-span coverage")
    if not enough_shared:
        failed_conditions.append("shared lexical terms")
    if not numeric_safe:
        failed_conditions.append("numeric agreement")
    if anchor_only:
        failed_conditions.append("overlap is limited to names or anchors")
    return _result(
        claim,
        language,
        verdict="insufficient",
        support_type="insufficient",
        reason=(
            "Local evidence is related but cannot safely support the claim; "
            "failed: " + ", ".join(failed_conditions or ["support policy"]) + "."
        ),
        contradiction_state="none",
        matches=top_matches,
    )


def _best_span_match(
    claim: Claim,
    evidence: Evidence,
    language: str,
) -> EvidenceMatch | None:
    claim_tokens = set(tokenize(claim.text, language=language))
    if not claim_tokens:
        return None
    candidates: list[EvidenceMatch] = []
    for start, end, text in _sentence_spans(evidence.snippet):
        source_language = detect_language(text, inherited=language).code
        token_language = source_language if source_language in {"en", "ru", "uk"} else language
        source_tokens = set(tokenize(text, language=token_language))
        overlap = claim_tokens & source_tokens
        if not overlap:
            continue
        claim_coverage = len(overlap) / len(claim_tokens)
        span_coverage = len(overlap) / len(source_tokens) if source_tokens else 0.0
        jaccard = len(overlap) / len(claim_tokens | source_tokens)
        score = round((claim_coverage * 0.65) + (span_coverage * 0.20) + (jaccard * 0.15), 4)
        coverage = EvidenceCoverage(
            claim_token_count=len(claim_tokens),
            source_token_count=len(source_tokens),
            overlap_token_count=len(overlap),
            meaningful_token_coverage=round(claim_coverage, 4),
            source_span_coverage=round(span_coverage, 4),
            shared_meaningful_tokens=tuple(sorted(overlap)),
        )
        span = SourceSpan(
            source_id=evidence.source_id,
            start_char=start,
            end_char=end,
            text=text,
        )
        candidates.append(
            EvidenceMatch(
                evidence=replace(evidence, snippet=text, score=score),
                source_span=span,
                coverage=coverage,
                support_score=score,
                contradiction_signals=tuple(
                    _contradiction_signals(claim, text, language, coverage)
                ),
            )
        )
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda item: (-item.support_score, item.source_span.start_char),
    )[0]


def _contradiction_signals(
    claim: Claim,
    source_span: str,
    language: str,
    coverage: EvidenceCoverage,
) -> list[str]:
    if coverage.meaningful_token_coverage < MIN_CONTRADICTION_RELEVANCE:
        return []
    signals: list[str] = []
    claim_tokens = set(tokenize(claim.text, language=language, remove_stopwords=False))
    source_tokens = set(tokenize(source_span, language=language, remove_stopwords=False))

    claim_values = _numeric_values(claim.text)
    source_values = _numeric_values(source_span)
    if claim_values and source_values and claim_values.isdisjoint(source_values):
        signals.append("numeric_mismatch")

    if bool(NEGATION_RE.search(normalize_text(claim.text))) != bool(
        NEGATION_RE.search(normalize_text(source_span))
    ):
        signals.append("negation_mismatch")

    for positive, negative in OPPOSITION_GROUPS:
        if (
            _contains_family(claim_tokens, positive)
            and _contains_family(source_tokens, negative)
        ) or (
            _contains_family(claim_tokens, negative)
            and _contains_family(source_tokens, positive)
        ):
            signals.append("opposing_predicate")
            break

    if _causal_direction_reversed(claim.text, source_span, language):
        signals.append("reversed_cause_and_effect")

    if (
        _contains_family(claim_tokens, HUMAN_TERMS)
        and _contains_family(source_tokens, ANIMAL_TERMS)
    ) or (
        _contains_family(claim_tokens, ANIMAL_TERMS)
        and _contains_family(source_tokens, HUMAN_TERMS)
    ):
        signals.append("population_scope_mismatch")
    return list(dict.fromkeys(signals))


def _causal_direction_reversed(claim: str, source: str, language: str) -> bool:
    claim_parts = _causal_parts(claim, language)
    source_parts = _causal_parts(source, language)
    if claim_parts is None or source_parts is None:
        return False
    claim_cause, claim_effect = claim_parts
    source_cause, source_effect = source_parts
    return (
        _token_overlap(claim_cause, source_effect, language) >= 0.6
        and _token_overlap(claim_effect, source_cause, language) >= 0.6
    )


def _causal_parts(text: str, language: str) -> tuple[str, str] | None:
    normalized = f" {normalize_text(text).casefold()} "
    for connector in CAUSE_CONNECTORS:
        if connector in normalized:
            left, right = normalized.split(connector, 1)
            if tokenize(left, language=language) and tokenize(right, language=language):
                if connector.strip() == "because":
                    return right, left
                return left, right
    return None


def _token_overlap(left: str, right: str, language: str) -> float:
    left_tokens = set(tokenize(left, language=language))
    right_tokens = set(tokenize(right, language=language))
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / min(len(left_tokens), len(right_tokens))


def _sentence_spans(text: str) -> list[tuple[int, int, str]]:
    if not text:
        return []
    spans: list[tuple[int, int, str]] = []
    start = 0
    for match in re.finditer(r"[.!?\u2026]+(?:\s+|$)|\n+", text):
        end = match.end()
        _append_span(spans, text, start, end)
        start = end
    if start < len(text):
        _append_span(spans, text, start, len(text))
    return spans or [(0, len(text), text)]


def _append_span(
    spans: list[tuple[int, int, str]],
    source: str,
    start: int,
    end: int,
) -> None:
    raw = source[start:end]
    left_trimmed = raw.lstrip()
    exact_start = start + (len(raw) - len(left_trimmed))
    exact_text = left_trimmed.rstrip()
    if exact_text:
        spans.append((exact_start, exact_start + len(exact_text), exact_text))


def _result(
    claim: Claim,
    language: str,
    *,
    verdict: str,
    support_type: str,
    reason: str,
    contradiction_state: str,
    matches: list[EvidenceMatch],
) -> ClaimCheckResult:
    best = matches[0]
    return ClaimCheckResult(
        claim_id=claim.id,
        claim=claim.text,
        verdict=verdict,
        confidence=round(best.support_score, 4),
        evidence=[item.evidence for item in matches],
        reason=reason,
        support_type=support_type,
        contradiction_state=contradiction_state,
        claim_language=language,
        matcher_version=MATCHER_VERSION,
        evidence_matches=matches,
        confidence_components={
            "meaningful_token_coverage": best.coverage.meaningful_token_coverage,
            "source_span_coverage": best.coverage.source_span_coverage,
            "support_score": best.support_score,
        },
    )


def _insufficient(claim: Claim, language: str, reason: str) -> ClaimCheckResult:
    return ClaimCheckResult(
        claim_id=claim.id,
        claim=claim.text,
        verdict="insufficient",
        confidence=0.0,
        reason=reason,
        support_type="insufficient",
        claim_language=language,
        matcher_version=MATCHER_VERSION,
    )


def _numeric_support_is_safe(claim: str, source: str) -> bool:
    claim_values = _numeric_values(claim)
    if not claim_values:
        return True
    source_values = _numeric_values(source)
    return bool(source_values) and claim_values <= source_values


def _numeric_values(text: str) -> set[str]:
    return {
        value.replace(" ", "").replace(",", ".").casefold()
        for value in NUMERIC_VALUE_RE.findall(text or "")
    }


def _anchor_only_overlap(claim: Claim, shared_lexical: set[str]) -> bool:
    entity_tokens = {
        token
        for entity in claim.detected_entities
        for token in tokenize(entity, language=claim.language)
    }
    return bool(shared_lexical) and shared_lexical <= entity_tokens


def _contains_family(tokens: set[str], family: frozenset[str]) -> bool:
    return any(
        token == root or token.startswith(root) or root.startswith(token)
        for token in tokens
        for root in family
        if len(token) >= 3 and len(root) >= 3
    )


def _is_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"\d+(?:[.,]\d+)?%?", value))
