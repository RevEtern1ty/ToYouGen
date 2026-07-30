from __future__ import annotations

import re
from dataclasses import replace
from difflib import SequenceMatcher

from core.production.content.script_fact_check.models import Claim

TRIGGER_WORDS = (
    "born",
    "died",
    "founded",
    "created",
    "discovered",
    "invented",
    "exiled",
    "convicted",
    "sentenced",
    "launched",
    "released",
    "built",
    "destroyed",
    "won",
    "lost",
    "first",
    "largest",
    "smallest",
    "oldest",
    "only",
    "never",
    "always",
    "according to",
    "caused",
    "led to",
)

HIGH_PRIORITY_TRIGGERS = {
    "born",
    "died",
    "convicted",
    "sentenced",
    "first",
    "largest",
    "smallest",
    "oldest",
    "only",
}

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

MONTH_RE = "|".join(MONTHS)
YEAR_RE = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b")
DATE_RE = re.compile(
    rf"\b(?:{MONTH_RE})\s+\d{{1,2}}(?:,\s*\d{{4}})?\b"
    rf"|\b\d{{1,2}}\s+(?:{MONTH_RE})\s+\d{{4}}\b"
    r"|\b(?:1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b"
)
NUMBER_RE = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?!\w)"
)
ENTITY_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z]+|[A-Z]{2,})"
    r"(?:\s+(?:of|the|and|de|da|del|la|van|von|[A-Z][A-Za-z]+|[A-Z]{2,}))*"
)

ENTITY_CONNECTORS = {"of", "the", "and", "de", "da", "del", "la", "van", "von"}
COMMON_CAPITALIZED_WORDS = {
    "A",
    "An",
    "And",
    "As",
    "At",
    "Before",
    "But",
    "By",
    "During",
    "For",
    "From",
    "He",
    "Her",
    "His",
    "I",
    "If",
    "In",
    "Into",
    "It",
    "Its",
    "Narrator",
    "On",
    "Or",
    "Our",
    "Scene",
    "She",
    "So",
    "That",
    "The",
    "Then",
    "There",
    "These",
    "They",
    "This",
    "Those",
    "To",
    "Voiceover",
    "We",
    "When",
    "Where",
    "While",
    "With",
}
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def extract_claims(script_text: str, *, max_claims: int = 30) -> list[Claim]:
    """
    Extract likely factual claims from script text using deterministic heuristics.
    """

    if max_claims <= 0:
        return []

    candidates: list[tuple[int, Claim]] = []
    seen_keys: list[str] = []

    for index, sentence in enumerate(_split_sentences(script_text)):
        sentence = _clean_sentence(sentence)

        if not _is_long_enough(sentence):
            continue

        detected_dates = _unique(DATE_RE.findall(sentence))
        detected_numbers = _unique(NUMBER_RE.findall(sentence))
        detected_entities = _detect_entities(sentence)
        triggers = _detect_triggers(sentence)

        if not (detected_dates or detected_numbers or detected_entities or triggers):
            continue

        dedupe_key = _normalize_for_dedupe(sentence)
        if _is_duplicate(dedupe_key, seen_keys):
            continue
        seen_keys.append(dedupe_key)

        priority = _priority(
            dates=detected_dates,
            entities=detected_entities,
            numbers=detected_numbers,
            triggers=triggers,
        )

        claim = Claim(
            id="",
            text=sentence,
            reason=_reason(detected_dates, detected_numbers, detected_entities, triggers),
            priority=priority,
            search_query=_search_query(sentence),
            detected_entities=detected_entities,
            detected_numbers=detected_numbers,
            detected_dates=detected_dates,
        )
        candidates.append((index, claim))

    candidates.sort(key=lambda item: (PRIORITY_ORDER[item[1].priority], item[0]))

    claims = []
    for claim_index, (_, claim) in enumerate(candidates[:max_claims], start=1):
        claims.append(replace(claim, id=f"claim_{claim_index:03d}"))

    return claims


def _split_sentences(text: str) -> list[str]:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    sentences: list[str] = []

    for block in re.split(r"\n+", normalized):
        block = block.strip()
        if not block:
            continue

        pieces = re.split(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])", block)
        for piece in pieces:
            piece = piece.strip()
            if piece:
                sentences.append(piece)

    return sentences


def _clean_sentence(sentence: str) -> str:
    cleaned = re.sub(r"^\s*[-*]\s+", "", sentence.strip())
    cleaned = re.sub(r"^\s*\d+[.)]\s+", "", cleaned)
    cleaned = re.sub(r"^\s*Scene\s+\d+\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^\s*(Narrator|Voiceover)\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _is_long_enough(sentence: str) -> bool:
    words = re.findall(r"\b\w+\b", sentence)
    return len(sentence) >= 15 and len(words) >= 4


def _detect_entities(sentence: str) -> list[str]:
    entities: list[str] = []

    for match in ENTITY_RE.finditer(sentence):
        candidate = re.sub(r"\s+", " ", match.group(0)).strip()
        words = candidate.split()
        significant = [word for word in words if word.lower() not in ENTITY_CONNECTORS]

        if not significant:
            continue

        if len(significant) == 1 and significant[0] in COMMON_CAPITALIZED_WORDS:
            continue

        if len(significant) == 1 and len(significant[0]) < 3:
            continue

        if candidate not in entities:
            entities.append(candidate)

    return entities


def _detect_triggers(sentence: str) -> list[str]:
    lower = sentence.lower()
    triggers = []

    for trigger in TRIGGER_WORDS:
        pattern = rf"\b{re.escape(trigger)}\b"
        if re.search(pattern, lower):
            triggers.append(trigger)

    return triggers


def _priority(
    *,
    dates: list[str],
    entities: list[str],
    numbers: list[str],
    triggers: list[str],
) -> str:
    if (dates and entities) or any(trigger in HIGH_PRIORITY_TRIGGERS for trigger in triggers):
        return "high"

    if numbers or entities:
        return "medium"

    return "low"


def _reason(
    dates: list[str],
    numbers: list[str],
    entities: list[str],
    triggers: list[str],
) -> str:
    parts = []

    if dates:
        parts.append("contains a date or year")
    if numbers:
        parts.append("contains a number")
    if entities:
        parts.append("contains a capitalized name or entity")
    if triggers:
        parts.append(f"contains factual trigger word(s): {', '.join(triggers)}")

    return "; ".join(parts) if parts else "looks factual"


def _search_query(sentence: str) -> str:
    query = re.sub(r"[^\w\s%$'\-]", " ", sentence)
    query = re.sub(r"\s+", " ", query).strip()
    return query[:180].rstrip()


def _normalize_for_dedupe(sentence: str) -> str:
    normalized = sentence.lower()
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _is_duplicate(candidate: str, seen: list[str]) -> bool:
    for existing in seen:
        if candidate == existing:
            return True
        if SequenceMatcher(None, candidate, existing).ratio() >= 0.9:
            return True
    return False


def _unique(values: list[str]) -> list[str]:
    unique_values: list[str] = []
    for value in values:
        if value and value not in unique_values:
            unique_values.append(value)
    return unique_values
