"""Select language-specific rules for script quality checks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.production.content.script_fact_check.language import (
    detect_language,
    normalize_locale,
    normalize_text,
    tokenize,
)


QUALITY_RULE_PACK_VERSION = "locale-rules/1"


@dataclass(frozen=True)
class LocaleRulePack:
    locale: str
    hook_patterns: tuple[str, ...]
    promise_patterns: tuple[str, ...]
    transition_patterns: tuple[str, ...]
    conclusion_patterns: tuple[str, ...]
    cta_patterns: tuple[str, ...]
    payoff_patterns: tuple[str, ...]
    placeholder_patterns: tuple[str, ...]


@dataclass(frozen=True)
class LocaleResolution:
    requested: str
    detected: str
    resolved: str
    fallback_used: bool
    mixed_language: bool


RULE_PACKS = {
    "en": LocaleRulePack(
        locale="en",
        hook_patterns=(
            r"\bimagine\b",
            r"\bwhat if\b",
            r"\bwhy (?:does|do|did|is|are|was|were|can|could|would)\b",
            r"\bfew people (?:know|realize|remember)\b",
            r"\bpicture this\b",
            r"\bhere(?:'s| is) (?:the mystery|the problem|the question)\b",
        ),
        promise_patterns=(
            r"\byou(?:'ll| will) (?:learn|discover|see|understand)\b",
            r"\bwe(?:'ll| will) (?:explain|show|trace|examine)\b",
            r"\bthis (?:story|video|episode) (?:explains|shows|reveals)\b",
        ),
        transition_patterns=(
            r"however",
            r"meanwhile",
            r"next",
            r"then",
            r"by contrast",
            r"at the same time",
            r"from here",
            r"yet",
        ),
        conclusion_patterns=(
            r"ultimately",
            r"finally",
            r"in conclusion",
            r"therefore",
            r"in the end",
            r"the answer",
            r"this is why",
        ),
        cta_patterns=(
            r"subscribe",
            r"follow",
            r"share",
            r"comment",
            r"watch next",
            r"read more",
        ),
        payoff_patterns=(
            r"the answer",
            r"we can now see",
            r"this explains",
            r"the evidence shows",
            r"in the end",
        ),
        placeholder_patterns=(
            r"\bTODO\b",
            r"\bTBD\b",
            r"\bplaceholder\b",
            r"lorem ipsum",
            r"\[insert[^\]]*\]",
        ),
    ),
    "ru": LocaleRulePack(
        locale="ru",
        hook_patterns=(
            r"\b\u043f\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u044c\u0442\u0435\b",
            r"\b\u0447\u0442\u043e,? \u0435\u0441\u043b\u0438\b",
            r"\b\u043f\u043e\u0447\u0435\u043c\u0443 (?:\u043c\u044b|\u043b\u044e\u0434\u0438|\u043e\u043d|\u043e\u043d\u0430|\u044d\u0442\u043e|\u0442\u0430\u043a)\b",
            r"\b\u043c\u0430\u043b\u043e \u043a\u0442\u043e (?:\u0437\u043d\u0430\u0435\u0442|\u043f\u043e\u043c\u043d\u0438\u0442|\u0437\u0430\u043c\u0435\u0447\u0430\u0435\u0442)\b",
            r"\b\u0432\u043e\u0442 \u0432 \u0447\u0435\u043c \u0437\u0430\u0433\u0430\u0434\u043a\u0430\b",
            r"\b\u0433\u043b\u0430\u0432\u043d\u044b\u0439 \u0432\u043e\u043f\u0440\u043e\u0441\b",
        ),
        promise_patterns=(
            r"\b\u0432\u044b \u0443\u0437\u043d\u0430\u0435\u0442\u0435\b",
            r"\b\u043c\u044b (?:\u0440\u0430\u0437\u0431\u0435\u0440\u0435\u043c|\u0440\u0430\u0437\u0431\u0435\u0440\u0451\u043c|\u043f\u043e\u043a\u0430\u0436\u0435\u043c|\u043e\u0431\u044a\u044f\u0441\u043d\u0438\u043c|\u043f\u0440\u043e\u0441\u043b\u0435\u0434\u0438\u043c)\b",
            r"\b\u044d\u0442\u043e \u0432\u0438\u0434\u0435\u043e (?:\u043e\u0431\u044a\u044f\u0441\u043d\u0438\u0442|\u043f\u043e\u043a\u0430\u0436\u0435\u0442|\u0440\u0430\u0441\u043a\u0440\u043e\u0435\u0442)\b",
        ),
        transition_patterns=(
            r"\u043e\u0434\u043d\u0430\u043a\u043e",
            r"\u043c\u0435\u0436\u0434\u0443 \u0442\u0435\u043c",
            r"\u0437\u0430\u0442\u0435\u043c",
            r"\u0434\u0430\u043b\u0435\u0435",
            r"\u0432 \u0442\u043e \u0436\u0435 \u0432\u0440\u0435\u043c\u044f",
            r"\u043d\u0430\u043f\u0440\u043e\u0442\u0438\u0432",
            r"\u043f\u043e\u0441\u043b\u0435 \u044d\u0442\u043e\u0433\u043e",
            r"\u0442\u0435\u043c \u043d\u0435 \u043c\u0435\u043d\u0435\u0435",
        ),
        conclusion_patterns=(
            r"\u0432 \u043a\u043e\u043d\u0435\u0447\u043d\u043e\u043c \u0441\u0447\u0435\u0442\u0435",
            r"\u0432 \u043a\u043e\u043d\u0435\u0447\u043d\u043e\u043c \u0441\u0447\u0451\u0442\u0435",
            r"\u043d\u0430\u043a\u043e\u043d\u0435\u0446",
            r"\u0432 \u0437\u0430\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u0435",
            r"\u0442\u0430\u043a\u0438\u043c \u043e\u0431\u0440\u0430\u0437\u043e\u043c",
            r"\u0432 \u0438\u0442\u043e\u0433\u0435",
            r"\u043e\u0442\u0432\u0435\u0442",
            r"\u0432\u043e\u0442 \u043f\u043e\u0447\u0435\u043c\u0443",
        ),
        cta_patterns=(
            r"\u043f\u043e\u0434\u043f\u0438\u0448\u0438\u0442\u0435\u0441\u044c",
            r"\u043f\u043e\u0434\u043f\u0438\u0441\u044b\u0432\u0430\u0439\u0442\u0435\u0441\u044c",
            r"\u043f\u043e\u0434\u0435\u043b\u0438\u0442\u0435\u0441\u044c",
            r"\u043d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0432 \u043a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u044f\u0445",
            r"\u0441\u043c\u043e\u0442\u0440\u0438\u0442\u0435 \u0434\u0430\u043b\u044c\u0448\u0435",
            r"\u0447\u0438\u0442\u0430\u0439\u0442\u0435 \u043f\u043e\u0434\u0440\u043e\u0431\u043d\u0435\u0435",
        ),
        payoff_patterns=(
            r"\u043e\u0442\u0432\u0435\u0442",
            r"\u0442\u0435\u043f\u0435\u0440\u044c \u043c\u044b \u0432\u0438\u0434\u0438\u043c",
            r"\u044d\u0442\u043e \u043e\u0431\u044a\u044f\u0441\u043d\u044f\u0435\u0442",
            r"\u0434\u0430\u043d\u043d\u044b\u0435 \u043f\u043e\u043a\u0430\u0437\u044b\u0432\u0430\u044e\u0442",
            r"\u0432 \u0438\u0442\u043e\u0433\u0435",
        ),
        placeholder_patterns=(
            r"\bTODO\b",
            r"\b\u0417\u0410\u041f\u041e\u041b\u041d\u0418\u0422\u042c\b",
            r"\b\u0412\u0421\u0422\u0410\u0412\u0418\u0422\u042c\b",
            r"\b\u0417\u0410\u0413\u041b\u0423\u0428\u041a\u0410\b",
        ),
    ),
    "uk": LocaleRulePack(
        locale="uk",
        hook_patterns=(
            r"\b\u0443\u044f\u0432\u0456\u0442\u044c\b",
            r"\b\u0449\u043e,? \u044f\u043a\u0431\u0438\b",
            r"\b\u0447\u043e\u043c\u0443 (?:\u043c\u0438|\u043b\u044e\u0434\u0438|\u0432\u0456\u043d|\u0432\u043e\u043d\u0430|\u0446\u0435|\u0442\u0430\u043a)\b",
            r"\b\u043c\u0430\u043b\u043e \u0445\u0442\u043e (?:\u0437\u043d\u0430\u0454|\u043f\u0430\u043c'\u044f\u0442\u0430\u0454|\u043f\u043e\u043c\u0456\u0447\u0430\u0454)\b",
            r"\b\u043e\u0441\u044c \u0443 \u0447\u043e\u043c\u0443 \u0437\u0430\u0433\u0430\u0434\u043a\u0430\b",
            r"\b\u0433\u043e\u043b\u043e\u0432\u043d\u0435 \u043f\u0438\u0442\u0430\u043d\u043d\u044f\b",
        ),
        promise_patterns=(
            r"\b\u0432\u0438 \u0434\u0456\u0437\u043d\u0430\u0454\u0442\u0435\u0441\u044f\b",
            r"\b\u043c\u0438 (?:\u043f\u043e\u044f\u0441\u043d\u0438\u043c\u043e|\u043f\u043e\u043a\u0430\u0436\u0435\u043c\u043e|\u043f\u0440\u043e\u0441\u0442\u0435\u0436\u0438\u043c\u043e|\u0440\u043e\u0437\u0431\u0435\u0440\u0435\u043c\u043e)\b",
            r"\b\u0446\u0435 \u0432\u0456\u0434\u0435\u043e (?:\u043f\u043e\u044f\u0441\u043d\u0438\u0442\u044c|\u043f\u043e\u043a\u0430\u0436\u0435|\u0440\u043e\u0437\u043a\u0440\u0438\u0454)\b",
        ),
        transition_patterns=(
            r"\u043e\u0434\u043d\u0430\u043a",
            r"\u0442\u0438\u043c \u0447\u0430\u0441\u043e\u043c",
            r"\u043f\u043e\u0442\u0456\u043c",
            r"\u0434\u0430\u043b\u0456",
            r"\u0432\u043e\u0434\u043d\u043e\u0447\u0430\u0441",
            r"\u043d\u0430\u0442\u043e\u043c\u0456\u0441\u0442\u044c",
            r"\u043f\u0456\u0441\u043b\u044f \u0446\u044c\u043e\u0433\u043e",
            r"\u043f\u0440\u043e\u0442\u0435",
        ),
        conclusion_patterns=(
            r"\u0437\u0440\u0435\u0448\u0442\u043e\u044e",
            r"\u043d\u0430\u0440\u0435\u0448\u0442\u0456",
            r"\u043d\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0435\u043d\u043d\u044f",
            r"\u0442\u0430\u043a\u0438\u043c \u0447\u0438\u043d\u043e\u043c",
            r"\u0443 \u043f\u0456\u0434\u0441\u0443\u043c\u043a\u0443",
            r"\u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u044c",
            r"\u043e\u0441\u044c \u0447\u043e\u043c\u0443",
        ),
        cta_patterns=(
            r"\u043f\u0456\u0434\u043f\u0438\u0448\u0456\u0442\u044c\u0441\u044f",
            r"\u043f\u0456\u0434\u043f\u0438\u0441\u0443\u0439\u0442\u0435\u0441\u044f",
            r"\u043f\u043e\u0434\u0456\u043b\u0456\u0442\u044c\u0441\u044f",
            r"\u043d\u0430\u043f\u0438\u0448\u0456\u0442\u044c \u0443 \u043a\u043e\u043c\u0435\u043d\u0442\u0430\u0440\u044f\u0445",
            r"\u0434\u0438\u0432\u0456\u0442\u044c\u0441\u044f \u0434\u0430\u043b\u0456",
            r"\u0447\u0438\u0442\u0430\u0439\u0442\u0435 \u0434\u043e\u043a\u043b\u0430\u0434\u043d\u0456\u0448\u0435",
        ),
        payoff_patterns=(
            r"\u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u044c",
            r"\u0442\u0435\u043f\u0435\u0440 \u043c\u0438 \u0431\u0430\u0447\u0438\u043c\u043e",
            r"\u0446\u0435 \u043f\u043e\u044f\u0441\u043d\u044e\u0454",
            r"\u0434\u0430\u043d\u0456 \u043f\u043e\u043a\u0430\u0437\u0443\u044e\u0442\u044c",
            r"\u0443 \u043f\u0456\u0434\u0441\u0443\u043c\u043a\u0443",
        ),
        placeholder_patterns=(
            r"\bTODO\b",
            r"\b\u0417\u0410\u041f\u041e\u0412\u041d\u0418\u0422\u0418\b",
            r"\b\u0412\u0421\u0422\u0410\u0412\u0418\u0422\u0418\b",
            r"\b\u0417\u0410\u0413\u041b\u0423\u0428\u041a\u0410\b",
        ),
    ),
}


def resolve_locale(content: str, requested: str | None) -> LocaleResolution:
    requested_code = normalize_locale(requested)
    detected = detect_language(content, inherited=requested_code).code
    mixed = detected == "mixed"
    if requested_code in RULE_PACKS:
        resolved = requested_code
        fallback = False
    elif detected in RULE_PACKS:
        resolved = detected
        fallback = True
    else:
        resolved = "en"
        fallback = True
    return LocaleResolution(
        requested=requested_code,
        detected=detected,
        resolved=resolved,
        fallback_used=fallback,
        mixed_language=mixed,
    )


def rule_pack(locale: str) -> LocaleRulePack:
    return RULE_PACKS[locale]


def contains_rule(text: str, patterns: tuple[str, ...]) -> bool:
    normalized = normalize_text(text).casefold()
    return any(re.search(pattern, normalized, flags=re.IGNORECASE) for pattern in patterns)


def meaningful_hook(text: str, pack: LocaleRulePack) -> bool:
    opening = normalize_text(text[:500])
    words = tokenize(opening, language=pack.locale, remove_stopwords=False, stem=False)
    if len(words) < 7:
        return False
    return contains_rule(opening, pack.hook_patterns)


def transition_present(text: str, pack: LocaleRulePack) -> bool:
    normalized = normalize_text(text).casefold()
    return any(
        re.match(rf"^(?:{pattern})(?:\b|\s|[,.:;])", normalized, re.IGNORECASE)
        for pattern in pack.transition_patterns
    )
