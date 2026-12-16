"""Score script structure and identify passages that need editorial review."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from core.domain.config.generation_config import ContentQualityConfig
from core.production.content.script_fact_check.claim_extractor import (
    extract_claims,
    extraction_coverage,
)
from core.production.content.script_fact_check.evidence_matcher import (
    match_claim_to_evidence,
)
from core.production.content.script_fact_check.models import Evidence
from core.production.content.quality_locales import (
    QUALITY_RULE_PACK_VERSION,
    contains_rule,
    meaningful_hook,
    resolve_locale,
    rule_pack,
    transition_present,
)
from core.production.content.editorial_rubric import (
    build_editorial_rubric,
    extract_source_anchors,
)
from core.production.content.script_fact_check.language import tokenize


ANALYZER_VERSION = "deterministic-content-quality/3"
_SCENE_HEADER_RE = re.compile(
    r"(?mi)^(?:Scene|\u0421\u0446\u0435\u043d\u0430)\s+(\d+)\s*:\s*(.*)$"
)
_TITLE_RE = re.compile(r"(?mi)^(?:Title|\u0417\u0430\u0433\u043e\u043b\u043e\u0432\u043e\u043a|\u041d\u0430\u0437\u0432\u0430)\s*:\s*.*$")
_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)?", re.UNICODE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_SOURCE_REF_RE = re.compile(r"\[source:([^\]]+)\]", re.IGNORECASE)
_SOURCE_MARKER_RE = re.compile(r"\[source[^\]]*\]", re.IGNORECASE)
_GENERIC_PLACEHOLDER_RE = re.compile(
    r"(?i)(?:\{\{[^}]+\}\}|\[insert[^\]]*\]|\[(?:TODO|TBD)\])"
)
_TERM_RE = re.compile(r"[^\W_]{12,}|\b[A-Z\u0410-\u042f\u0406\u0407\u0404\u0490]{3,}\b", re.UNICODE)


@dataclass(frozen=True)
class ContentQualityAnalysis:
    status: str
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    metrics: dict[str, Any]
    recommendations: tuple[str, ...]
    evidence: tuple[dict[str, Any], ...]
    unresolved_claims: tuple[dict[str, Any], ...]
    editorial_rubric: dict[str, Any]
    source_anchors: tuple[dict[str, Any], ...]


def analyze_content_quality(
    content: str,
    *,
    config: ContentQualityConfig,
    target_duration_sec: int,
    scene_mode: str,
    fixed_scene_count: int | None,
    max_scenes: int,
    evidence_items: list[Evidence],
    valid_source_ids: set[str],
    locale: str | None = None,
    story_plan: dict[str, Any] | None = None,
    story_beats: tuple[dict[str, Any], ...] = (),
) -> ContentQualityAnalysis:
    blockers: list[str] = []
    warnings: list[str] = []
    recommendations: list[str] = []
    normalized = content.strip() if isinstance(content, str) else ""
    locale_resolution = resolve_locale(normalized, locale)
    rules = rule_pack(locale_resolution.resolved)
    scenes = _scenes(normalized)
    words = _words(normalized)
    word_count = len(words)

    if not normalized:
        blockers.append("Script is empty.")
    if word_count and len(set(word.lower() for word in words)) < 3:
        blockers.append("Script has too little distinct content to be useful.")
    if not word_count:
        blockers.append("Script contains no readable words.")

    empty_scene_indexes = [
        index for index, scene in enumerate(scenes, start=1) if not _words(scene)
    ]
    if empty_scene_indexes:
        blockers.append(
            "Empty scenes: " + ", ".join(map(str, empty_scene_indexes)) + "."
        )

    scene_keys = [_normalize_sentence(scene) for scene in scenes if scene.strip()]
    duplicate_scene_count = sum(
        count - 1 for count in Counter(scene_keys).values() if count > 1
    )
    if duplicate_scene_count:
        blockers.append(
            f"Duplicate scene bodies detected: {duplicate_scene_count}."
        )

    scene_word_counts = [len(_words(scene)) for scene in scenes]
    short_scenes = [
        index
        for index, count in enumerate(scene_word_counts, start=1)
        if count and count < config.min_scene_words
    ]
    long_scenes = [
        index
        for index, count in enumerate(scene_word_counts, start=1)
        if count > config.max_scene_words
    ]
    if short_scenes:
        warnings.append(
            "Scenes below the configured word minimum: "
            + ", ".join(map(str, short_scenes))
            + "."
        )
    if long_scenes:
        warnings.append(
            "Scenes above the configured word maximum: "
            + ", ".join(map(str, long_scenes))
            + "."
        )

    scene_count = len(scenes)
    if scene_count > max_scenes:
        blockers.append(
            f"Scene count {scene_count} exceeds configured maximum {max_scenes}."
        )
    if (
        scene_mode == "fixed"
        and fixed_scene_count is not None
        and scene_count != fixed_scene_count
    ):
        blockers.append(
            f"Scene count {scene_count} does not match fixed count "
            f"{fixed_scene_count}."
        )

    estimated_duration_sec = (
        round(word_count / config.words_per_minute * 60) if word_count else 0
    )
    duration_delta_ratio = (
        abs(estimated_duration_sec - target_duration_sec) / target_duration_sec
        if target_duration_sec > 0
        else 0.0
    )
    if duration_delta_ratio > config.duration_tolerance_ratio:
        warnings.append(
            "Estimated duration is outside the configured tolerance: "
            f"{estimated_duration_sec}s versus {target_duration_sec}s target."
        )

    sentences = [
        sentence.strip()
        for sentence in _SENTENCE_RE.split(_TITLE_RE.sub("", normalized))
        if len(_words(sentence)) >= 5
    ]
    sentence_counts = Counter(_normalize_sentence(item) for item in sentences)
    repeated_sentences = {
        sentence: count
        for sentence, count in sentence_counts.items()
        if count > config.max_repeated_sentence_occurrences
    }
    if repeated_sentences:
        warnings.append(
            f"Repeated sentences exceed the configured limit: "
            f"{len(repeated_sentences)}."
        )

    ngrams = _ngrams(words, config.repeated_ngram_size)
    ngram_counts = Counter(ngrams)
    repeated_ngrams = {
        " ".join(ngram): count
        for ngram, count in ngram_counts.items()
        if count > config.max_repeated_ngram_occurrences
    }
    if repeated_ngrams:
        warnings.append(
            f"Repeated {config.repeated_ngram_size}-grams exceed the "
            f"configured limit: {len(repeated_ngrams)}."
        )

    placeholders = sorted(set(_GENERIC_PLACEHOLDER_RE.findall(normalized)))
    if contains_rule(normalized, rules.placeholder_patterns):
        placeholders.append("locale_placeholder")
    if placeholders:
        blockers.append("Unresolved placeholders remain in the script.")

    filler_hits = sorted(
        filler
        for filler in config.prohibited_filler
        if filler.casefold() in normalized.casefold()
    )
    if filler_hits:
        blockers.append(
            "Prohibited filler phrases found: " + ", ".join(filler_hits) + "."
        )

    rule_sentences = _rule_sentences(normalized)
    opening = (rule_sentences[0] if rule_sentences else normalized)[:500]
    hook_present = meaningful_hook(opening, rules)
    if config.require_hook and not hook_present:
        warnings.append("Opening does not contain a detectable hook.")

    ending = (rule_sentences[-1] if rule_sentences else normalized)[-700:]
    promise_present = contains_rule(opening, rules.promise_patterns)
    conclusion_present = contains_rule(ending, rules.conclusion_patterns)
    if config.require_conclusion and not conclusion_present:
        warnings.append("Conclusion appears weak or unresolved.")

    cta_present = contains_rule(ending, rules.cta_patterns)
    if config.require_cta and not cta_present:
        warnings.append("Required call to action was not detected.")

    transition_count = sum(
        1 for scene in scenes[1:] if transition_present(scene, rules)
    )
    transition_ratio = (
        transition_count / (scene_count - 1) if scene_count > 1 else 1.0
    )
    if config.require_transitions and scene_count > 1 and transition_ratio < 0.5:
        warnings.append("Transitions between scenes are too sparse.")

    refs = [item.strip() for item in _SOURCE_REF_RE.findall(normalized)]
    markers = _SOURCE_MARKER_RE.findall(normalized)
    malformed_ref_count = len(markers) - len(refs)
    if malformed_ref_count:
        blockers.append(
            f"Malformed source references detected: {malformed_ref_count}."
        )
    invalid_refs = sorted(set(refs) - valid_source_ids)
    if invalid_refs:
        blockers.append(
            "Unknown source IDs: " + ", ".join(invalid_refs) + "."
        )

    claims = extract_claims(normalized, language=locale_resolution.resolved)
    extraction = extraction_coverage(normalized, claims)
    claim_results = [
        match_claim_to_evidence(claim, evidence_items) for claim in claims
    ]
    evidence = tuple(result.to_dict() for result in claim_results)
    unresolved = tuple(
        {
            "claim_id": result.claim_id,
            "claim": result.claim,
            "support_type": result.support_type,
            "confidence": result.confidence,
            "contradiction_state": result.contradiction_state,
            "reason": result.reason,
        }
        for result in claim_results
        if result.support_type in {"insufficient", "unsupported", "contradicted"}
    )
    contradicted_count = sum(
        result.support_type == "contradicted" for result in claim_results
    )
    insufficient_count = sum(
        result.support_type in {"insufficient", "unsupported"}
        for result in claim_results
    )
    if contradicted_count:
        blockers.append(
            f"Contradicted factual claims detected: {contradicted_count}."
        )
    if insufficient_count:
        warnings.append(
            f"Factual claims without sufficient local support: {insufficient_count}."
        )
    if extraction["suspicious"]:
        blockers.append("Factual claim extraction coverage is suspiciously low.")

    payoff_present = _payoff_present(
        opening,
        ending,
        locale=locale_resolution.resolved,
        conclusion_present=conclusion_present,
        payoff_patterns=rules.payoff_patterns,
    )
    curiosity_gap_opened = hook_present
    if curiosity_gap_opened and not payoff_present:
        warnings.append("Opening curiosity gap has no detectable payoff.")

    terminology_density = (
        len(_TERM_RE.findall(normalized)) / word_count if word_count else 0.0
    )
    excessive_terminology = terminology_density > 0.18
    if excessive_terminology:
        warnings.append("Terminology density may be excessive for the audience.")
    if locale_resolution.mixed_language:
        warnings.append("Mixed-language script detected; locale rules use the configured pack.")

    factual_density = round(len(claims) * 100 / word_count, 3) if word_count else 0.0
    if factual_density < config.min_factual_claims_per_100_words:
        warnings.append(
            "Factual claim density is below the configured minimum: "
            f"{factual_density} per 100 words."
        )

    if duplicate_scene_count or repeated_sentences or repeated_ngrams:
        recommendations.append(
            "Remove repeated material and give each scene a distinct job."
        )
    if not hook_present and config.require_hook:
        recommendations.append(
            "Open with a concrete question, contrast, or sourced fact."
        )
    if not conclusion_present and config.require_conclusion:
        recommendations.append("Resolve the central question in the final scene.")
    if invalid_refs or malformed_ref_count:
        recommendations.append(
            "Use only enabled managed IDs in [source:source_id] references."
        )
    if unresolved:
        recommendations.append(
            "Revise or source every insufficient and contradicted claim."
        )
    if curiosity_gap_opened and not payoff_present:
        recommendations.append("Answer the opening question in the conclusion.")
    if duration_delta_ratio > config.duration_tolerance_ratio:
        recommendations.append(
            "Adjust scene lengths to match the target duration and pacing."
        )

    metrics = {
        "word_count": word_count,
        "distinct_word_count": len(set(word.casefold() for word in words)),
        "scene_count": scene_count,
        "scene_word_counts": scene_word_counts,
        "estimated_duration_sec": estimated_duration_sec,
        "target_duration_sec": target_duration_sec,
        "duration_delta_ratio": round(duration_delta_ratio, 4),
        "pacing": config.pacing,
        "words_per_minute": config.words_per_minute,
        "duplicate_scene_count": duplicate_scene_count,
        "repeated_sentence_count": len(repeated_sentences),
        "repeated_ngram_count": len(repeated_ngrams),
        "placeholder_count": len(placeholders),
        "prohibited_filler_count": len(filler_hits),
        "hook_present": hook_present,
        "promise_present": promise_present,
        "conclusion_present": conclusion_present,
        "cta_present": cta_present,
        "transition_ratio": round(transition_ratio, 4),
        "factual_claim_count": len(claims),
        "factual_claims_per_100_words": factual_density,
        "insufficient_claim_count": insufficient_count,
        "unsupported_claim_count": insufficient_count,
        "contradicted_claim_count": contradicted_count,
        "extraction_suspicious": extraction["suspicious"],
        "extraction_metrics": extraction,
        "curiosity_gap_opened": curiosity_gap_opened,
        "payoff_present": payoff_present,
        "terminology_density": round(terminology_density, 4),
        "excessive_terminology": excessive_terminology,
        "locale_requested": locale_resolution.requested,
        "locale_detected": locale_resolution.detected,
        "locale_resolved": locale_resolution.resolved,
        "locale_fallback_used": locale_resolution.fallback_used,
        "locale_rule_pack_version": QUALITY_RULE_PACK_VERSION,
        "malformed_source_ref_count": malformed_ref_count,
        "invalid_source_ref_count": len(invalid_refs),
        "style_preset": config.style_preset,
        "target_audience": config.target_audience,
    }
    source_anchors = extract_source_anchors(normalized, valid_source_ids)
    editorial_rubric = build_editorial_rubric(
        metrics,
        story_plan=story_plan,
        beats=story_beats,
        source_anchors=source_anchors,
    )
    status = "blocked" if blockers else ("warning" if warnings else "passed")
    return ContentQualityAnalysis(
        status=status,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        metrics=metrics,
        recommendations=tuple(dict.fromkeys(recommendations)),
        evidence=evidence,
        unresolved_claims=unresolved,
        editorial_rubric=editorial_rubric.to_dict(),
        source_anchors=source_anchors,
    )


def _scenes(text: str) -> list[str]:
    matches = list(_SCENE_HEADER_RE.finditer(text))
    if not matches:
        cleaned = _TITLE_RE.sub("", text).strip()
        return [cleaned] if text else []
    scenes = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        scenes.append(text[start:end].strip())
    return scenes


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")


def _normalize_sentence(text: str) -> str:
    return " ".join(word.casefold() for word in _words(text))


def _rule_sentences(text: str) -> list[str]:
    without_headers = _SCENE_HEADER_RE.sub("", _TITLE_RE.sub("", text))
    return [
        sentence.strip()
        for sentence in _SENTENCE_RE.split(without_headers)
        if sentence.strip()
    ]


def _payoff_present(
    opening: str,
    ending: str,
    *,
    locale: str,
    conclusion_present: bool,
    payoff_patterns: tuple[str, ...],
) -> bool:
    if not conclusion_present:
        return False
    if contains_rule(ending, payoff_patterns):
        return True
    opening_tokens = set(tokenize(opening, language=locale))
    ending_tokens = set(tokenize(ending, language=locale))
    if not opening_tokens or not ending_tokens:
        return False
    shared = opening_tokens & ending_tokens
    return len(shared) / min(len(opening_tokens), len(ending_tokens)) >= 0.15


def _ngrams(words: list[str], size: int) -> list[tuple[str, ...]]:
    normalized = [word.casefold() for word in words]
    return [
        tuple(normalized[index : index + size])
        for index in range(max(0, len(normalized) - size + 1))
    ]
