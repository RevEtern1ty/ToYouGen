"""Extract checkable claims and their positions in the script."""

from __future__ import annotations

import re
from dataclasses import replace
from difflib import SequenceMatcher
from typing import Any

from core.production.content.script_fact_check.language import (
    detect_language,
    normalize_text,
)
from core.production.content.script_fact_check.models import Claim


TRIGGER_WORDS = {
    "en": (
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
        "proved",
        "showed",
        "found",
    ),
    "ru": (
        "\u0440\u043e\u0434\u0438\u043b\u0441\u044f",
        "\u0440\u043e\u0434\u0438\u043b\u0430\u0441\u044c",
        "\u0443\u043c\u0435\u0440",
        "\u0443\u043c\u0435\u0440\u043b\u0430",
        "\u043e\u0441\u043d\u043e\u0432\u0430\u043d",
        "\u0441\u043e\u0437\u0434\u0430\u043d",
        "\u043e\u0442\u043a\u0440\u044b\u0442",
        "\u0438\u0437\u043e\u0431\u0440\u0435\u0442\u0435\u043d",
        "\u0438\u0437\u043e\u0431\u0440\u0435\u0442\u0451\u043d",
        "\u043e\u0441\u0443\u0434\u0438\u043b\u0438",
        "\u043f\u0440\u0438\u0433\u043e\u0432\u043e\u0440\u0438\u043b\u0438",
        "\u0437\u0430\u043f\u0443\u0449\u0435\u043d",
        "\u0432\u044b\u043f\u0443\u0449\u0435\u043d",
        "\u043f\u043e\u0441\u0442\u0440\u043e\u0435\u043d",
        "\u0440\u0430\u0437\u0440\u0443\u0448\u0435\u043d",
        "\u043f\u043e\u0431\u0435\u0434\u0438\u043b",
        "\u043f\u0440\u043e\u0438\u0433\u0440\u0430\u043b",
        "\u043f\u0435\u0440\u0432\u044b\u0439",
        "\u043a\u0440\u0443\u043f\u043d\u0435\u0439\u0448\u0438\u0439",
        "\u0435\u0434\u0438\u043d\u0441\u0442\u0432\u0435\u043d\u043d\u044b\u0439",
        "\u043d\u0438\u043a\u043e\u0433\u0434\u0430",
        "\u0432\u0441\u0435\u0433\u0434\u0430",
        "\u0441\u043e\u0433\u043b\u0430\u0441\u043d\u043e",
        "\u0432\u044b\u0437\u0432\u0430\u043b",
        "\u043f\u0440\u0438\u0432\u0435\u043b \u043a",
        "\u043f\u0440\u0438\u0432\u0451\u043b \u043a",
        "\u0434\u043e\u043a\u0430\u0437\u0430\u043b",
        "\u043f\u043e\u043a\u0430\u0437\u0430\u043b\u043e",
        "\u043e\u0431\u043d\u0430\u0440\u0443\u0436\u0438\u043b\u0438",
    ),
    "uk": (
        "\u043d\u0430\u0440\u043e\u0434\u0438\u0432\u0441\u044f",
        "\u043d\u0430\u0440\u043e\u0434\u0438\u043b\u0430\u0441\u044f",
        "\u043f\u043e\u043c\u0435\u0440",
        "\u043f\u043e\u043c\u0435\u0440\u043b\u0430",
        "\u0437\u0430\u0441\u043d\u043e\u0432\u0430\u043d\u0438\u0439",
        "\u0441\u0442\u0432\u043e\u0440\u0435\u043d\u0438\u0439",
        "\u0432\u0456\u0434\u043a\u0440\u0438\u0442\u0438\u0439",
        "\u0432\u0438\u043d\u0430\u0439\u0448\u043e\u0432",
        "\u0437\u0430\u0441\u0443\u0434\u0438\u043b\u0438",
        "\u0437\u0430\u043f\u0443\u0449\u0435\u043d\u0438\u0439",
        "\u0432\u0438\u043f\u0443\u0449\u0435\u043d\u0438\u0439",
        "\u043f\u043e\u0431\u0443\u0434\u043e\u0432\u0430\u043d\u0438\u0439",
        "\u0437\u0440\u0443\u0439\u043d\u043e\u0432\u0430\u043d\u0438\u0439",
        "\u043f\u0435\u0440\u0435\u043c\u0456\u0433",
        "\u043f\u0440\u043e\u0433\u0440\u0430\u0432",
        "\u043f\u0435\u0440\u0448\u0438\u0439",
        "\u043d\u0430\u0439\u0431\u0456\u043b\u044c\u0448\u0438\u0439",
        "\u0454\u0434\u0438\u043d\u0438\u0439",
        "\u043d\u0456\u043a\u043e\u043b\u0438",
        "\u0437\u0430\u0432\u0436\u0434\u0438",
        "\u0437\u0433\u0456\u0434\u043d\u043e",
        "\u0441\u043f\u0440\u0438\u0447\u0438\u043d\u0438\u0432",
        "\u043f\u0440\u0438\u0437\u0432\u0456\u0432 \u0434\u043e",
        "\u0434\u043e\u0432\u0456\u0432",
        "\u043f\u043e\u043a\u0430\u0437\u0430\u043b\u043e",
        "\u0432\u0438\u044f\u0432\u0438\u043b\u0438",
    ),
}
HIGH_PRIORITY_TRIGGERS = frozenset(
    {
        "born",
        "died",
        "convicted",
        "sentenced",
        "first",
        "largest",
        "smallest",
        "oldest",
        "only",
        "\u0440\u043e\u0434\u0438\u043b\u0441\u044f",
        "\u0440\u043e\u0434\u0438\u043b\u0430\u0441\u044c",
        "\u0443\u043c\u0435\u0440",
        "\u0443\u043c\u0435\u0440\u043b\u0430",
        "\u043f\u0435\u0440\u0432\u044b\u0439",
        "\u0435\u0434\u0438\u043d\u0441\u0442\u0432\u0435\u043d\u043d\u044b\u0439",
        "\u043d\u0430\u0440\u043e\u0434\u0438\u0432\u0441\u044f",
        "\u043d\u0430\u0440\u043e\u0434\u0438\u043b\u0430\u0441\u044f",
        "\u043f\u043e\u043c\u0435\u0440",
        "\u043f\u043e\u043c\u0435\u0440\u043b\u0430",
        "\u043f\u0435\u0440\u0448\u0438\u0439",
        "\u0454\u0434\u0438\u043d\u0438\u0439",
    }
)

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
    "\u044f\u043d\u0432\u0430\u0440\u044f",
    "\u0444\u0435\u0432\u0440\u0430\u043b\u044f",
    "\u043c\u0430\u0440\u0442\u0430",
    "\u0430\u043f\u0440\u0435\u043b\u044f",
    "\u043c\u0430\u044f",
    "\u0438\u044e\u043d\u044f",
    "\u0438\u044e\u043b\u044f",
    "\u0430\u0432\u0433\u0443\u0441\u0442\u0430",
    "\u0441\u0435\u043d\u0442\u044f\u0431\u0440\u044f",
    "\u043e\u043a\u0442\u044f\u0431\u0440\u044f",
    "\u043d\u043e\u044f\u0431\u0440\u044f",
    "\u0434\u0435\u043a\u0430\u0431\u0440\u044f",
    "\u0441\u0456\u0447\u043d\u044f",
    "\u043b\u044e\u0442\u043e\u0433\u043e",
    "\u0431\u0435\u0440\u0435\u0437\u043d\u044f",
    "\u043a\u0432\u0456\u0442\u043d\u044f",
    "\u0442\u0440\u0430\u0432\u043d\u044f",
    "\u0447\u0435\u0440\u0432\u043d\u044f",
    "\u043b\u0438\u043f\u043d\u044f",
    "\u0441\u0435\u0440\u043f\u043d\u044f",
    "\u0432\u0435\u0440\u0435\u0441\u043d\u044f",
    "\u0436\u043e\u0432\u0442\u043d\u044f",
    "\u043b\u0438\u0441\u0442\u043e\u043f\u0430\u0434\u0430",
    "\u0433\u0440\u0443\u0434\u043d\u044f",
)

MONTH_RE = "|".join(re.escape(item) for item in MONTHS)
YEAR_RE = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b")
DATE_RE = re.compile(
    rf"\b(?:{MONTH_RE})\s+\d{{1,2}}(?:,\s*\d{{4}})?\b"
    rf"|\b\d{{1,2}}\s+(?:{MONTH_RE})\s+\d{{4}}\b"
    r"|\b(?:1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:[ ,.]\d{3})+|\d+)(?:[.,]\d+)?%?(?!\w)"
)
WORD_RE = re.compile(r"[^\W_]+(?:['\u2019\u02bc-][^\W_]+)?", re.UNICODE)
SCENE_PREFIX_RE = re.compile(
    r"^\s*(?:Scene|\u0421\u0446\u0435\u043d\u0430)\s+\d+\s*:\s*",
    re.IGNORECASE,
)
VOICE_PREFIX_RE = re.compile(
    r"^\s*(?:Narrator|Voiceover|\u0414\u0438\u043a\u0442\u043e\u0440|\u041e\u043f\u043e\u0432\u0456\u0434\u0430\u0447)\s*:\s*",
    re.IGNORECASE,
)
TITLE_PREFIX_RE = re.compile(
    r"^\s*(?:Title|\u0417\u0430\u0433\u043e\u043b\u043e\u0432\u043e\u043a|\u041d\u0430\u0437\u0432\u0430)\s*:\s*",
    re.IGNORECASE,
)
COMMON_CAPITALIZED_WORDS = frozenset(
    {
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
        "In",
        "It",
        "Narrator",
        "On",
        "Or",
        "Scene",
        "She",
        "That",
        "The",
        "Then",
        "This",
        "To",
        "Voiceover",
        "We",
        "When",
        "While",
        "With",
        "\u0410",
        "\u0412",
        "\u0418",
        "\u041d\u0430",
        "\u041d\u043e",
        "\u041e\u043d",
        "\u041e\u043d\u0430",
        "\u0421\u0446\u0435\u043d\u0430",
        "\u0426\u0435",
        "\u0412\u0456\u043d",
        "\u0412\u043e\u043d\u0430",
    }
)
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def extract_claims(
    script_text: str,
    *,
    max_claims: int = 30,
    language: str | None = None,
) -> list[Claim]:
    """Extract likely factual claims with deterministic Unicode heuristics."""

    if max_claims <= 0:
        return []

    document_language = detect_language(script_text, inherited=language)
    candidates: list[tuple[int, Claim]] = []
    seen_keys: list[str] = []

    for index, sentence in enumerate(split_sentences(script_text)):
        sentence = _clean_sentence(sentence)
        if not _is_long_enough(sentence):
            continue

        claim_language = detect_language(
            sentence,
            inherited=(
                document_language.code
                if document_language.code in {"en", "ru", "uk"}
                else language
            ),
        )
        detected_dates = _unique(DATE_RE.findall(sentence))
        detected_numbers = _unique(NUMBER_RE.findall(sentence))
        detected_entities = _detect_entities(sentence)
        triggers = _detect_triggers(sentence, claim_language.code)

        if not (detected_dates or detected_numbers or detected_entities or triggers):
            continue

        dedupe_key = _normalize_for_dedupe(sentence)
        if _is_duplicate(dedupe_key, seen_keys):
            continue
        seen_keys.append(dedupe_key)

        claim = Claim(
            id="",
            text=sentence,
            reason=_reason(
                detected_dates,
                detected_numbers,
                detected_entities,
                triggers,
            ),
            priority=_priority(
                dates=detected_dates,
                entities=detected_entities,
                numbers=detected_numbers,
                triggers=triggers,
            ),
            search_query=_search_query(sentence),
            detected_entities=detected_entities,
            detected_numbers=detected_numbers,
            detected_dates=detected_dates,
            language=claim_language.code,
            language_confidence=round(claim_language.confidence, 4),
        )
        candidates.append((index, claim))

    candidates.sort(key=lambda item: (PRIORITY_ORDER[item[1].priority], item[0]))
    return [
        replace(claim, id=f"claim_{claim_index:03d}")
        for claim_index, (_, claim) in enumerate(candidates[:max_claims], start=1)
    ]


def extraction_coverage(
    script_text: str,
    claims: list[Claim],
) -> dict[str, Any]:
    words = WORD_RE.findall(normalize_text(script_text))
    sentences = [item for item in split_sentences(script_text) if _is_long_enough(item)]
    word_count = len(words)
    sentence_count = len(sentences)
    claim_count = len(claims)
    claims_per_100_words = round(claim_count * 100 / word_count, 3) if word_count else 0.0
    minimum_expected = 0
    if word_count >= 120:
        minimum_expected = max(2, min(10, word_count // 250))
    suspicious = bool(
        word_count >= 120
        and (
            claim_count < minimum_expected
            or (sentence_count >= 8 and claims_per_100_words < 0.5)
        )
    )
    language = detect_language(script_text)
    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "claim_count": claim_count,
        "claims_per_100_words": claims_per_100_words,
        "minimum_expected_claims": minimum_expected,
        "suspicious": suspicious,
        "document_language": language.code,
        "language_confidence": round(language.confidence, 4),
    }


def split_sentences(text: str) -> list[str]:
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    sentences: list[str] = []
    for block in re.split(r"\n+", normalized):
        block = block.strip()
        if not block:
            continue
        pieces = re.split(
            r"(?<=[.!?\u2026])\s+(?=(?:[\"'\u201c\u00ab(\[])?[^\W_])",
            block,
            flags=re.UNICODE,
        )
        sentences.extend(piece.strip() for piece in pieces if piece.strip())
    return sentences


def _clean_sentence(sentence: str) -> str:
    cleaned = re.sub(r"^\s*[-*]\s+", "", sentence.strip())
    cleaned = re.sub(r"^\s*\d+[.)]\s+", "", cleaned)
    if TITLE_PREFIX_RE.match(cleaned):
        return ""
    cleaned = SCENE_PREFIX_RE.sub("", cleaned)
    cleaned = VOICE_PREFIX_RE.sub("", cleaned)
    return normalize_text(cleaned)


def _is_long_enough(sentence: str) -> bool:
    words = WORD_RE.findall(sentence)
    return len(sentence) >= 15 and len(words) >= 4


def _detect_entities(sentence: str) -> list[str]:
    words = list(WORD_RE.finditer(sentence))
    entities: list[str] = []
    current: list[str] = []
    for index, match in enumerate(words):
        token = match.group(0)
        capitalized = token[:1].isupper() or (token.isupper() and len(token) > 1)
        connector = token.casefold() in {"of", "the", "de", "von", "van"}
        if capitalized or (connector and current):
            current.append(token)
            continue
        _append_entity(entities, current, sentence_start=(index - len(current) == 0))
        current = []
    _append_entity(entities, current, sentence_start=(len(current) == len(words)))
    return entities


def _append_entity(
    entities: list[str],
    words: list[str],
    *,
    sentence_start: bool,
) -> None:
    if not words:
        return
    while words and words[-1].casefold() in {"of", "the", "de", "von", "van"}:
        words.pop()
    words[:] = [word for word in words if len(word) > 1]
    if not words:
        return
    candidate = " ".join(words)
    if len(words) == 1 and (candidate in COMMON_CAPITALIZED_WORDS or len(candidate) < 3):
        return
    if sentence_start and len(words) == 1 and not candidate.isupper():
        return
    if candidate not in entities:
        entities.append(candidate)


def _detect_triggers(sentence: str, language: str) -> list[str]:
    normalized = normalize_text(sentence).casefold()
    languages = [language] if language in TRIGGER_WORDS else list(TRIGGER_WORDS)
    triggers: list[str] = []
    for locale in languages:
        for trigger in TRIGGER_WORDS[locale]:
            if re.search(rf"(?<!\w){re.escape(trigger)}(?!\w)", normalized):
                triggers.append(trigger)
    return _unique(triggers)


def _priority(
    *,
    dates: list[str],
    entities: list[str],
    numbers: list[str],
    triggers: list[str],
) -> str:
    if (dates and entities) or any(item in HIGH_PRIORITY_TRIGGERS for item in triggers):
        return "high"
    if numbers or entities or triggers:
        return "medium"
    return "low"


def _reason(
    dates: list[str],
    numbers: list[str],
    entities: list[str],
    triggers: list[str],
) -> str:
    parts: list[str] = []
    if dates:
        parts.append("contains a date or year")
    if numbers:
        parts.append("contains a number")
    if entities:
        parts.append("contains a named entity")
    if triggers:
        parts.append(f"contains factual trigger word(s): {', '.join(triggers)}")
    return "; ".join(parts) if parts else "looks factual"


def _search_query(sentence: str) -> str:
    query = re.sub(r"[^\w\s%'\u2019\u02bc-]", " ", sentence, flags=re.UNICODE)
    return re.sub(r"\s+", " ", query).strip()[:180].rstrip()


def _normalize_for_dedupe(sentence: str) -> str:
    normalized = normalize_text(sentence).casefold()
    normalized = re.sub(r"[^\w\s]", " ", normalized, flags=re.UNICODE)
    return re.sub(r"\s+", " ", normalized).strip()


def _is_duplicate(candidate: str, seen: list[str]) -> bool:
    return any(
        candidate == existing
        or SequenceMatcher(None, candidate, existing).ratio() >= 0.9
        for existing in seen
    )


def _unique(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        if value and value not in result:
            result.append(value)
    return result
