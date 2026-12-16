"""Resolve language rules for claim extraction and evidence matching."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


SUPPORTED_LANGUAGES = frozenset({"en", "ru", "uk"})
TOKENIZER_VERSION = "unicode-words/2"

_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019\u02bc-][^\W_]+)?", re.UNICODE)
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_UKRAINIAN_MARKERS_RE = re.compile(r"[\u0456\u0457\u0454\u0491\u0406\u0407\u0404\u0490]")
_RUSSIAN_MARKERS_RE = re.compile(r"[\u044b\u044d\u044a\u0451\u042b\u042d\u042a\u0401]")

_LANGUAGE_HINTS = {
    "en": frozenset(
        {
            "and",
            "are",
            "as",
            "because",
            "but",
            "for",
            "from",
            "in",
            "is",
            "of",
            "that",
            "the",
            "this",
            "to",
            "was",
            "were",
            "with",
        }
    ),
    "ru": frozenset(
        {
            "\u0431\u044b\u043b",
            "\u0431\u044b\u043b\u0430",
            "\u0431\u044b\u043b\u0438",
            "\u0432",
            "\u0434\u043b\u044f",
            "\u0435\u0433\u043e",
            "\u0438\u0437",
            "\u0438",
            "\u043a\u0430\u043a",
            "\u043a\u043e\u0442\u043e\u0440\u044b\u0439",
            "\u043d\u0430",
            "\u043d\u0435",
            "\u043d\u043e",
            "\u043e\u043d",
            "\u043e\u043d\u0430",
            "\u043e\u0442",
            "\u043f\u043e",
            "\u0447\u0442\u043e",
            "\u044d\u0442\u043e",
        }
    ),
    "uk": frozenset(
        {
            "\u0431\u0443\u0432",
            "\u0431\u0443\u043b\u0430",
            "\u0431\u0443\u043b\u0438",
            "\u0432",
            "\u0432\u0456\u0434",
            "\u0434\u043b\u044f",
            "\u0439\u043e\u0433\u043e",
            "\u0437",
            "\u0456",
            "\u044f\u043a",
            "\u044f\u043a\u0438\u0439",
            "\u043d\u0430",
            "\u043d\u0435",
            "\u0430\u043b\u0435",
            "\u0432\u0456\u043d",
            "\u0432\u043e\u043d\u0430",
            "\u043f\u043e",
            "\u0449\u043e",
            "\u0446\u0435",
        }
    ),
}

STOPWORDS = {
    "en": _LANGUAGE_HINTS["en"]
    | frozenset(
        {
            "a",
            "about",
            "after",
            "an",
            "at",
            "be",
            "been",
            "before",
            "by",
            "did",
            "do",
            "does",
            "during",
            "has",
            "have",
            "he",
            "her",
            "his",
            "into",
            "it",
            "its",
            "not",
            "on",
            "or",
            "she",
            "than",
            "their",
            "they",
            "through",
            "we",
            "which",
            "who",
            "will",
            "you",
        }
    ),
    "ru": _LANGUAGE_HINTS["ru"]
    | frozenset(
        {
            "\u0430",
            "\u0431\u0435\u0437",
            "\u0431\u044b",
            "\u0431\u044b\u043b\u043e",
            "\u0434\u043e",
            "\u0435\u0451",
            "\u0436\u0435",
            "\u0437\u0430",
            "\u0438\u043b\u0438",
            "\u0438\u0445",
            "\u043a",
            "\u043a\u043e",
            "\u043c\u044b",
            "\u043e",
            "\u043e\u0431",
            "\u043e\u043d\u0438",
            "\u043f\u0440\u0438",
            "\u0441",
            "\u0441\u043e",
            "\u0442\u0430\u043a",
            "\u0443",
            "\u0447\u0435\u043c",
            "\u044d\u0442\u0430",
            "\u044d\u0442\u0438",
            "\u044d\u0442\u043e\u0442",
        }
    ),
    "uk": _LANGUAGE_HINTS["uk"]
    | frozenset(
        {
            "\u0430",
            "\u0431\u0435\u0437",
            "\u0431\u0438",
            "\u0431\u0443\u043b\u043e",
            "\u0434\u043e",
            "\u0457\u0457",
            "\u0436\u0435",
            "\u0437\u0430",
            "\u0430\u0431\u043e",
            "\u0457\u0445",
            "\u0434\u043e",
            "\u043c\u0438",
            "\u043f\u0440\u043e",
            "\u0432\u043e\u043d\u0438",
            "\u043f\u0440\u0438",
            "\u0437",
            "\u0437\u0456",
            "\u0442\u0430\u043a",
            "\u0443",
            "\u0447\u0438\u043c",
            "\u0446\u044f",
            "\u0446\u0456",
            "\u0446\u0435\u0439",
        }
    ),
}

_SLAVIC_SUFFIXES = tuple(
    sorted(
        {
            "\u0438\u044f\u043c\u0438",
            "\u044f\u043c\u0438",
            "\u0430\u043c\u0438",
            "\u043e\u0433\u043e",
            "\u0435\u043c\u0443",
            "\u043e\u043c\u0443",
            "\u0438\u043c\u0438",
            "\u044b\u043c\u0438",
            "\u0456\u0441\u0442\u044c",
            "\u043e\u0441\u0442\u0438",
            "\u0435\u043d\u043d\u044f",
            "\u0430\u043d\u043d\u044f",
            "\u0443\u0432\u0430\u0442\u0438",
            "\u043e\u0432\u0430\u0442\u044c",
            "\u0438\u043b\u0430",
            "\u0438\u043b\u0438",
            "\u0435\u043d\u043e",
            "\u0435\u043d\u0430",
            "\u0435\u043d\u044b",
            "\u044b\u043b\u043e",
            "\u0430\u043b\u0438",
            "\u0435\u043b\u0438",
            "\u0430\u043b\u0430",
            "\u0438\u0442\u044c",
            "\u0438\u0442\u0438",
            "\u0430\u0442\u044c",
            "\u044f\u0442\u0438",
            "\u043e\u0433\u043e",
            "\u043e\u043c\u0443",
            "\u0430\u043c\u0438",
            "\u044f\u043c\u0438",
            "\u0430\u0445",
            "\u044f\u0445",
            "\u0438\u0439",
            "\u044b\u0439",
            "\u0456\u0439",
            "\u0438\u0435",
            "\u044b\u0435",
            "\u043e\u0457",
            "\u043e\u044e",
            "\u0430\u044f",
            "\u044f\u044f",
            "\u043e\u0435",
            "\u0435\u0435",
            "\u043e\u044e",
            "\u0435\u0439",
            "\u043e\u0432",
            "\u0435\u0432",
            "\u0456\u0432",
            "\u043e\u043c",
            "\u0435\u043c",
            "\u0430\u043c",
            "\u044f\u043c",
            "\u0443",
            "\u044e",
            "\u0430",
            "\u044f",
            "\u0438",
            "\u0456",
            "\u044b",
            "\u0435",
            "\u043e",
        },
        key=len,
        reverse=True,
    )
)


@dataclass(frozen=True)
class ClaimLanguage:
    code: str
    confidence: float
    inherited: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "confidence": round(self.confidence, 4),
            "inherited": self.inherited,
        }


def normalize_locale(value: str | None) -> str:
    normalized = normalize_text(value or "").casefold().replace("_", "-")
    aliases = {
        "english": "en",
        "en-us": "en",
        "en-gb": "en",
        "russian": "ru",
        "\u0440\u0443\u0441\u0441\u043a\u0438\u0439": "ru",
        "ru-ru": "ru",
        "ukrainian": "uk",
        "\u0443\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430": "uk",
        "\u0443\u043a\u0440\u0430\u0438\u043d\u0441\u043a\u0438\u0439": "uk",
        "uk-ua": "uk",
        "ua": "uk",
    }
    candidate = aliases.get(normalized, normalized.split("-", 1)[0])
    return candidate if candidate in SUPPORTED_LANGUAGES else "und"


def detect_language(
    text: str,
    *,
    inherited: str | None = None,
) -> ClaimLanguage:
    normalized = normalize_text(text)
    tokens = [item.casefold() for item in _WORD_RE.findall(normalized)]
    inherited_code = normalize_locale(inherited)
    if not tokens:
        return ClaimLanguage(
            inherited_code if inherited_code != "und" else "und",
            0.0,
            inherited=inherited_code != "und",
        )

    cyrillic_count = len(_CYRILLIC_RE.findall(normalized))
    latin_count = len(_LATIN_RE.findall(normalized))
    letters = cyrillic_count + latin_count
    if letters and cyrillic_count / letters >= 0.2 and latin_count / letters >= 0.2:
        return ClaimLanguage("mixed", 0.7)

    scores = {
        code: sum(token in hints for token in tokens)
        for code, hints in _LANGUAGE_HINTS.items()
    }
    if _UKRAINIAN_MARKERS_RE.search(normalized):
        scores["uk"] += 3
    if _RUSSIAN_MARKERS_RE.search(normalized):
        scores["ru"] += 3
    if latin_count > cyrillic_count:
        scores["en"] += 2
    elif cyrillic_count:
        scores["ru"] += 1

    best = max(scores, key=lambda code: (scores[code], code == inherited_code))
    best_score = scores[best]
    if best_score == 0 and inherited_code != "und":
        return ClaimLanguage(inherited_code, 0.35, inherited=True)
    if best_score == 0:
        return ClaimLanguage("und", 0.0)
    total = sum(scores.values()) or best_score
    return ClaimLanguage(best, min(1.0, 0.55 + (best_score / total) * 0.45))


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "")
    normalized = normalized.replace("\u2019", "'").replace("\u02bc", "'")
    return re.sub(r"\s+", " ", normalized).strip()


def tokenize(
    text: str,
    *,
    language: str | None = None,
    remove_stopwords: bool = True,
    stem: bool = True,
) -> list[str]:
    locale = normalize_locale(language)
    raw = [token.casefold().replace("\u0451", "\u0435") for token in _WORD_RE.findall(normalize_text(text))]
    stopwords = STOPWORDS.get(locale, frozenset()) if remove_stopwords else frozenset()
    result: list[str] = []
    for token in raw:
        if len(token) <= 1 or token in stopwords:
            continue
        result.append(_stem_token(token, locale) if stem else token)
    return result


def _stem_token(token: str, locale: str) -> str:
    if locale not in {"ru", "uk"} or len(token) < 5 or token.isdigit():
        return token
    for suffix in _SLAVIC_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token
