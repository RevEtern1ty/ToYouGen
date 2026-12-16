"""Propose title and thumbnail combinations based on the project story."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping

from core.domain.story import StoryPlan
from core.domain.thumbnail_hypotheses import (
    PROMISE_REVIEW_CHECKS,
    THUMBNAIL_HYPOTHESIS_VERSION,
    ThumbnailHypothesisSet,
    TitleThumbnailHypothesis,
)
from exceptions.validation import ValidationError


_WORD_RE = re.compile(r"[\w'-]+", re.UNICODE)
_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "what",
    "why",
    "with",
}


def build_thumbnail_hypotheses(
    *,
    topic: str,
    final_script_revision_id: str,
    outline_revision_id: str,
    story_plan: Mapping[str, Any],
) -> ThumbnailHypothesisSet:
    try:
        story = StoryPlan.from_dict(story_plan)
    except (TypeError, ValueError) as exc:
        raise ValidationError("story plan is invalid for packaging review") from exc
    promise_terms = _terms(story.core_promise)
    question_title = _title(story.primary_question)
    causal_title = _title(f"The evidence chain behind {story.core_promise}")
    payoff_title = _title(f"{story.opening_hook}: what the evidence resolves")
    hypotheses = (
        _hypothesis(
            hypothesis_id="hypothesis_evidence_question",
            angle="evidence_question",
            title=question_title,
            thumbnail_text=_thumbnail_text(story.primary_question),
            thumbnail_concept=(
                "One evidence artifact beside a restrained question mark, with "
                "clear negative space and no fabricated subject."
            ),
            promise_alignment_basis=(
                f"Uses the story's primary question: {story.primary_question}"
            ),
            evidence_boundary=(
                "Show only an approved source artifact or a clearly labeled reconstruction."
            ),
            misleading_risk=(
                "A question mark can imply uncertainty beyond the sourced record; "
                "confirm the framing is proportionate."
            ),
            promise_terms=promise_terms,
        ),
        _hypothesis(
            hypothesis_id="hypothesis_causal_chain",
            angle="causal_chain",
            title=causal_title,
            thumbnail_text=_thumbnail_text(story.causal_spine[-1]),
            thumbnail_concept=(
                "A three-step evidence chain using one source, one mechanism, and "
                "one supported consequence."
            ),
            promise_alignment_basis=(
                f"Visualizes the causal spine that supports: {story.core_promise}"
            ),
            evidence_boundary=(
                "Every arrow and consequence must map to an approved causal-spine step."
            ),
            misleading_risk=(
                "A clean chain can overstate causality; label uncertainty and omitted branches."
            ),
            promise_terms=promise_terms,
        ),
        _hypothesis(
            hypothesis_id="hypothesis_hook_payoff",
            angle="hook_payoff",
            title=payoff_title,
            thumbnail_text=_thumbnail_text(story.final_payoff),
            thumbnail_concept=(
                "A before-and-after evidence contrast that echoes the opening hook "
                "without revealing or exaggerating the payoff."
            ),
            promise_alignment_basis=(
                f"Connects the opening hook to the planned payoff: {story.final_payoff}"
            ),
            evidence_boundary=(
                "Both sides of the contrast must be sourced and use the same comparison scope."
            ),
            misleading_risk=(
                "A contrast can manufacture drama; reject the option if the source "
                "difference is not materially meaningful."
            ),
            promise_terms=promise_terms,
        ),
    )
    warnings = tuple(
        f"{item.hypothesis_id} has weak lexical overlap with the core promise."
        for item in hypotheses
        if item.automated_signals["promise_term_overlap"] < 0.2
    )
    payload = {
        "hypothesis_version": THUMBNAIL_HYPOTHESIS_VERSION,
        "topic": topic,
        "final_script_revision_id": final_script_revision_id,
        "outline_revision_id": outline_revision_id,
        "hypotheses": [item.to_dict() for item in hypotheses],
    }
    set_sha256 = hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    return ThumbnailHypothesisSet(
        topic=topic,
        final_script_revision_id=final_script_revision_id,
        outline_revision_id=outline_revision_id,
        set_sha256=set_sha256,
        hypotheses=hypotheses,
        automated_summary="WARNINGS" if warnings else "REVIEW_REQUIRED",
        warnings=warnings,
        human_review_required=True,
        review_checklist=PROMISE_REVIEW_CHECKS,
        limitations=(
            "Lexical overlap cannot establish that a title or thumbnail is honest, "
            "clear, or persuasive.",
            "A human editor must compare the selected packaging with the approved "
            "promise, evidence boundary, and final payoff.",
        ),
    )


def unavailable_thumbnail_hypotheses(reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "human_review_required": True,
    }


def _hypothesis(
    *,
    hypothesis_id: str,
    angle: str,
    title: str,
    thumbnail_text: str,
    thumbnail_concept: str,
    promise_alignment_basis: str,
    evidence_boundary: str,
    misleading_risk: str,
    promise_terms: set[str],
) -> TitleThumbnailHypothesis:
    title_terms = _terms(title)
    thumbnail_terms = _terms(thumbnail_text)
    return TitleThumbnailHypothesis(
        hypothesis_id=hypothesis_id,
        angle=angle,
        title=title,
        thumbnail_text=thumbnail_text,
        thumbnail_concept=thumbnail_concept,
        promise_alignment_basis=promise_alignment_basis,
        evidence_boundary=evidence_boundary,
        misleading_risk=misleading_risk,
        automated_signals={
            "title_length": len(title),
            "thumbnail_word_count": len(thumbnail_text.split()),
            "promise_term_overlap": _overlap(title_terms, promise_terms),
            "title_thumbnail_term_overlap": _overlap(
                title_terms,
                thumbnail_terms,
            ),
            "subjective_status": "REVIEW_REQUIRED",
        },
    )


def _title(value: str) -> str:
    compact = " ".join(value.split()).strip(" .:")
    if not compact:
        compact = "Evidence-led story"
    return compact if len(compact) <= 100 else compact[:97].rstrip() + "..."


def _thumbnail_text(value: str) -> str:
    words = [
        match.group(0)
        for match in _WORD_RE.finditer(value)
        if match.group(0).casefold() not in _STOP_WORDS
    ][:5]
    return " ".join(words) or "Evidence in context"


def _terms(value: str) -> set[str]:
    return {
        match.group(0).casefold()
        for match in _WORD_RE.finditer(value)
        if match.group(0).casefold() not in _STOP_WORDS
    }


def _overlap(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return round(len(left & right) / len(left | right), 4)
