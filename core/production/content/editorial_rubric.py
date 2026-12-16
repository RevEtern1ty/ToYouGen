"""Combine source anchors, automated measurements and human review criteria."""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from core.domain.editorial import EditorialDimension, EditorialRubric


_SOURCE_ANCHOR_RE = re.compile(r"\[source:([^\]]+)\]", re.IGNORECASE)


def extract_source_anchors(
    content: str,
    valid_source_ids: set[str] | None = None,
) -> tuple[dict[str, Any], ...]:
    valid_ids = set(valid_source_ids or set())
    return tuple(
        {
            "source_id": match.group(1).strip(),
            "start_char": match.start(),
            "end_char": match.end(),
            "valid": (
                match.group(1).strip() in valid_ids
                if valid_source_ids is not None
                else None
            ),
        }
        for match in _SOURCE_ANCHOR_RE.finditer(content or "")
    )


def strip_source_anchors(content: str) -> str:
    without_anchors = _SOURCE_ANCHOR_RE.sub("", content or "")
    lines = [
        re.sub(r"[ \t]{2,}", " ", line).strip()
        for line in without_anchors.splitlines()
    ]
    return "\n".join(lines).strip()


def build_editorial_rubric(
    metrics: Mapping[str, Any],
    *,
    story_plan: Mapping[str, Any] | None = None,
    beats: Sequence[Mapping[str, Any]] = (),
    source_anchors: Sequence[Mapping[str, Any]] = (),
) -> EditorialRubric:
    story = dict(story_plan or {})
    beat_items = [dict(item) for item in beats if isinstance(item, Mapping)]
    anchor_items = [
        dict(item) for item in source_anchors if isinstance(item, Mapping)
    ]
    invalid_anchor_count = sum(item.get("valid") is False for item in anchor_items)
    source_ids = sorted(
        {
            str(item.get("source_id"))
            for item in anchor_items
            if item.get("source_id")
        }
    )
    dimensions = (
        _human_dimension(
            "hook_clarity",
            {
                "hook_indicator_present": bool(metrics.get("hook_present")),
                "planned_opening_hook": story.get("opening_hook"),
            },
            "Automated rules can locate hook indicators but cannot judge whether "
            "the hook is compelling or honest.",
            "Review the first beat against the audience, promise, and evidence boundary.",
        ),
        _human_dimension(
            "promise_clarity",
            {
                "promise_indicator_present": bool(metrics.get("promise_present")),
                "planned_core_promise": story.get("core_promise"),
            },
            "Promise wording and delivery require an editor to compare the "
            "opening with the final payoff.",
            "State one concrete viewer promise and verify that the script fulfills it.",
            warning=not bool(story.get("core_promise")),
        ),
        _human_dimension(
            "causal_progression",
            {
                "causal_spine_steps": len(story.get("causal_spine", [])),
                "beat_count": len(beat_items),
                "transition_ratio": metrics.get("transition_ratio"),
            },
            "A causal spine and transitions are structural evidence, not proof "
            "that the reasoning is persuasive.",
            "Check that every causal step follows from sourced evidence and "
            "remove unsupported leaps.",
            warning=len(story.get("causal_spine", [])) < 2,
        ),
        _human_dimension(
            "scene_necessity",
            {
                "scene_count": metrics.get("scene_count"),
                "duplicate_scene_count": metrics.get("duplicate_scene_count"),
                "scene_word_counts": metrics.get("scene_word_counts"),
            },
            "Duplicate detection is objective, while whether each scene earns "
            "its place is an editorial decision.",
            "Give every scene a distinct function or merge it with the scene "
            "that serves the same purpose.",
            blocker=_positive(metrics.get("duplicate_scene_count")),
        ),
        _human_dimension(
            "evidence_integration",
            {
                "source_anchor_count": len(anchor_items),
                "source_ids": source_ids,
                "unsupported_claim_count": metrics.get("unsupported_claim_count"),
                "contradicted_claim_count": metrics.get("contradicted_claim_count"),
            },
            "Anchor presence and matcher results expose evidence links but do "
            "not establish narrative fairness.",
            "Place source anchors next to scoped claims and review each "
            "paraphrase against the exact source span.",
            blocker=_positive(metrics.get("contradicted_claim_count")),
            warning=(not anchor_items or _positive(metrics.get("unsupported_claim_count"))),
        ),
        _human_dimension(
            "transition_quality",
            {"transition_ratio": metrics.get("transition_ratio")},
            "Transition frequency does not measure whether transitions preserve "
            "logic and viewer orientation.",
            "Read scene boundaries aloud and rewrite abrupt or purely formulaic transitions.",
            warning=_number(metrics.get("transition_ratio"), 0.0) < 0.5,
        ),
        _objective_dimension(
            "repetition",
            {
                "duplicate_scene_count": metrics.get("duplicate_scene_count"),
                "repeated_sentence_count": metrics.get("repeated_sentence_count"),
                "repeated_ngram_count": metrics.get("repeated_ngram_count"),
            },
            "Repeated scene bodies are blockers; repeated sentences and n-grams "
            "are review warnings.",
            "Remove accidental repetition while retaining deliberate callbacks.",
            blocker=_positive(metrics.get("duplicate_scene_count")),
            warning=(
                _positive(metrics.get("repeated_sentence_count"))
                or _positive(metrics.get("repeated_ngram_count"))
            ),
        ),
        _human_dimension(
            "cognitive_load",
            {
                "terminology_density": metrics.get("terminology_density"),
                "excessive_terminology": metrics.get("excessive_terminology"),
            },
            "Terminology density is a proxy; audience comprehension still requires human review.",
            "Define unfamiliar terms, add examples, or reduce concepts introduced in one beat.",
            warning=bool(metrics.get("excessive_terminology")),
        ),
        _human_dimension(
            "visualizability",
            {
                "beat_count": len(beat_items),
                "beats_with_visual_intent": sum(
                    bool(item.get("visual_intent")) for item in beat_items
                ),
                "visual_intents": sorted(
                    {
                        str(item.get("visual_intent"))
                        for item in beat_items
                        if item.get("visual_intent")
                    }
                ),
            },
            "Visual-intent coverage cannot determine whether the proposed image "
            "communicates clearly.",
            "Review every beat for a specific, producible visual action rather "
            "than a generic card.",
            warning=(
                not beat_items
                or any(not item.get("visual_intent") for item in beat_items)
            ),
        ),
        _objective_dimension(
            "pacing",
            {
                "estimated_duration_sec": metrics.get("estimated_duration_sec"),
                "target_duration_sec": metrics.get("target_duration_sec"),
                "duration_delta_ratio": metrics.get("duration_delta_ratio"),
                "words_per_minute": metrics.get("words_per_minute"),
            },
            "Duration and word-rate measurements flag structural pacing risk.",
            "Adjust beat and scene lengths, then confirm pacing in a narrated playback.",
            warning=_number(metrics.get("duration_delta_ratio"), 0.0) > 0.2,
        ),
        _human_dimension(
            "payoff",
            {
                "curiosity_gap_opened": metrics.get("curiosity_gap_opened"),
                "payoff_indicator_present": metrics.get("payoff_present"),
                "planned_final_payoff": story.get("final_payoff"),
            },
            "A lexical payoff indicator cannot prove that the opening promise was fulfilled.",
            "Compare the final answer with the opening question and make the resolution explicit.",
            warning=(
                bool(metrics.get("curiosity_gap_opened"))
                and not bool(metrics.get("payoff_present"))
            ),
        ),
        _human_dimension(
            "conclusion",
            {
                "conclusion_indicator_present": metrics.get("conclusion_present"),
                "planned_conclusion": story.get("practical_conclusion"),
                "planned_callback": story.get("callback"),
            },
            "Conclusion markers do not establish whether the conclusion is earned or useful.",
            "State the supported conclusion, remaining uncertainty, and callback "
            "without adding a new claim.",
            warning=not bool(metrics.get("conclusion_present")),
        ),
        _human_dimension(
            "language_quality",
            {
                "locale_requested": metrics.get("locale_requested"),
                "locale_detected": metrics.get("locale_detected"),
                "mixed_language": metrics.get("locale_detected") == "mixed",
                "distinct_word_count": metrics.get("distinct_word_count"),
            },
            "Locale rules detect patterns but cannot certify tone, fluency, or cultural fit.",
            "Perform a native-language read-through and correct mixed-language "
            "or awkward phrasing.",
            warning=metrics.get("locale_detected") == "mixed",
        ),
        _objective_dimension(
            "source_coverage",
            {
                "source_anchor_count": len(anchor_items),
                "unique_source_count": len(source_ids),
                "invalid_source_anchor_count": invalid_anchor_count,
                "extraction_suspicious": metrics.get("extraction_suspicious"),
                "unsupported_claim_count": metrics.get("unsupported_claim_count"),
            },
            "This dimension reports explicit anchor and deterministic claim-coverage signals.",
            "Add valid anchors beside factual claims and resolve suspicious or "
            "unsupported extraction results.",
            blocker=(
                invalid_anchor_count > 0
                or bool(metrics.get("extraction_suspicious"))
            ),
            warning=(
                not anchor_items
                or _positive(metrics.get("unsupported_claim_count"))
            ),
        ),
    )
    statuses = {item.status for item in dimensions}
    summary = (
        "BLOCKED"
        if "BLOCKER" in statuses
        else "WARNINGS"
        if "WARNING" in statuses
        else "REVIEW_REQUIRED"
    )
    return EditorialRubric(
        dimensions=dimensions,
        automated_summary=summary,
        human_review_required=True,
        limitations=(
            "Deterministic indicators cannot measure originality, emotional "
            "impact, fairness, or audience fit.",
            "A qualified human editor must review every dimension before publication.",
        ),
    )


def _human_dimension(
    dimension_id: str,
    measured_evidence: dict[str, Any],
    explanation: str,
    remediation: str,
    *,
    blocker: bool = False,
    warning: bool = False,
) -> EditorialDimension:
    status = "BLOCKER" if blocker else "WARNING" if warning else "REVIEW"
    return EditorialDimension(
        dimension_id=dimension_id,
        status=status,
        assessment_scope="human_judgment",
        measured_evidence=measured_evidence,
        explanation=explanation,
        remediation=remediation,
    )


def _objective_dimension(
    dimension_id: str,
    measured_evidence: dict[str, Any],
    explanation: str,
    remediation: str,
    *,
    blocker: bool = False,
    warning: bool = False,
) -> EditorialDimension:
    status = "BLOCKER" if blocker else "WARNING" if warning else "PASS"
    return EditorialDimension(
        dimension_id=dimension_id,
        status=status,
        assessment_scope="objective_indicator",
        measured_evidence=measured_evidence,
        explanation=explanation,
        remediation=remediation,
    )


def _positive(value: Any) -> bool:
    return _number(value, 0.0) > 0


def _number(value: Any, fallback: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    return float(value)
