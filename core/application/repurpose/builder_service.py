"""Select knowledge items and populate the chosen product recipe."""

from __future__ import annotations

import re
from typing import Any, Iterable

from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    KnowledgeType,
    ListingDraft,
    OriginType,
    ProductContentSlot,
    ProductFamily,
    ProductRecipe,
    VerificationStatus,
    canonical_sha256,
)
from exceptions.validation import ValidationError


class ProductBuilderService:
    def build_slots(
        self,
        recipe: ProductRecipe,
        catalog: KnowledgeCatalogRevision,
        *,
        selected_knowledge_ids: Iterable[str] | None = None,
    ) -> tuple[ProductContentSlot, ...]:
        selected_sequence = tuple(dict.fromkeys(selected_knowledge_ids or ()))
        if len(selected_sequence) > 100:
            raise ValidationError("a product may select at most 100 knowledge items")
        selected = set(selected_sequence)
        candidates = [
            item
            for item in catalog.items
            if item.type in recipe.knowledge_types
            and item.approval_status != "rejected"
            and not item.stale
            and (
                item.verification_status
                in {VerificationStatus.VERIFIED, VerificationStatus.OVERRIDDEN}
            )
        ]
        if selected:
            candidates = [item for item in candidates if item.knowledge_id in selected]
            selected_order = {
                knowledge_id: index
                for index, knowledge_id in enumerate(selected_sequence)
            }
            candidates.sort(
                key=lambda item: selected_order.get(item.knowledge_id, len(selected_order))
            )
        if recipe.recipe_id in {"timeline_card_set", "timeline_poster"}:
            candidates.sort(
                key=lambda item: (item.date_label or "9999", item.knowledge_id)
            )
        elif recipe.recipe_id == "illustrated_mini_guide":
            candidates = _round_robin_types(candidates, recipe.knowledge_types)
        elif recipe.recipe_id == "quiz_worksheet_pack":
            priority = {
                KnowledgeType.QUESTION: 0,
                KnowledgeType.LEARNING_OBJECTIVE: 1,
                KnowledgeType.FACT: 2,
                KnowledgeType.PERSON: 3,
                KnowledgeType.CONCEPT: 4,
            }
            candidates.sort(
                key=lambda item: (priority.get(item.type, 99), item.knowledge_id)
            )
        limit = len(selected_sequence) if selected_sequence else recipe.recommended_items
        candidates = candidates[:limit]
        return tuple(
            ProductContentSlot(
                slot_id=f"slot_{index:03d}",
                knowledge_id=item.knowledge_id,
                title=_product_title(item, recipe),
                body=item.short_body,
                original_body=item.body,
                enabled=True,
                order=index,
                visual_revision_id=(
                    item.visual_refs[0]
                    if item.visual_refs and recipe.family != ProductFamily.ACTIVITY
                    else None
                ),
                origin=OriginType.DETERMINISTIC,
                provenance={
                    "knowledge_id": item.knowledge_id,
                    "language": item.language,
                    "origin_hash": item.origin_hash,
                    "knowledge_snapshot_sha256": canonical_sha256(
                        item.to_dict()
                    ),
                    "source_refs": list(item.source_refs),
                    "claim_refs": list(item.claim_refs),
                    "scene_refs": list(item.scene_refs),
                    "script_revision": item.script_revision,
                    "verification_status": item.verification_status.value,
                    "knowledge_type": item.type.value,
                    "evidence_strength": item.evidence_strength,
                    "date_label": item.date_label,
                },
                answer=(
                    item.answer
                    or (
                        item.short_body
                        if recipe.recipe_id == "quiz_worksheet_pack"
                        else None
                    )
                ),
            )
            for index, item in enumerate(candidates, start=1)
        )

    def listing(
        self,
        *,
        product_title: str,
        recipe: ProductRecipe,
        slots: tuple[ProductContentSlot, ...],
        output_profiles: tuple[str, ...],
        language: str = "en",
    ) -> ListingDraft:
        enabled = [slot for slot in slots if slot.enabled]
        formats = _formats(output_profiles)
        count = len(enabled)
        description, summary, printing, usage, disclosure = _listing_copy(
            language, product_title, count
        )
        tags = _tags(product_title, recipe.display_name, language)
        contents = _contents(language, count, output_profiles)
        return ListingDraft(
            title=product_title[:140],
            short_summary=summary,
            description=description,
            tags=tags,
            keywords=tags,
            contents=contents,
            file_formats=formats or ("PDF",),
            printing_instructions=printing,
            usage_notes=usage,
            ai_disclosure=disclosure,
            origin=OriginType.DETERMINISTIC,
        )


def _tags(title: str, recipe_name: str, language: str) -> tuple[str, ...]:
    words = re.findall(
        r"[^\W_]+", f"{title} {recipe_name}".casefold(), re.UNICODE
    )
    values: list[str] = []
    generic = (
        ("\u043f\u0435\u0447\u0430\u0442\u043d\u044b\u0439 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b", "\u0446\u0438\u0444\u0440\u043e\u0432\u043e\u0439 \u0444\u0430\u0439\u043b", "\u0443\u0447\u0435\u0431\u043d\u044b\u0439 \u0440\u0435\u0441\u0443\u0440\u0441")
        if language.casefold().startswith("ru")
        else (recipe_name.casefold(), "printable", "digital download", "learning resource")
    )
    for value in (*generic, *words):
        compact = " ".join(value.split())[:20].strip()
        if compact and compact not in values:
            values.append(compact)
    return tuple(values[:13])


def _product_title(item: Any, recipe: ProductRecipe) -> str:
    if item.date_label and recipe.recipe_id in {"timeline_card_set", "timeline_poster"}:
        title = str(item.title).strip()
        date_label = str(item.date_label).strip()
        prefix = re.compile(
            rf"^(?:(?:in|v|u|\u0432|\u0443)\s+)?{re.escape(date_label)}"
            rf"(?:\s+(?:year|\u0433\u043e\u0434\u0443|\u0440\u043e\u0446\u0456))?\s*[,;:\-\u2013\u2014]?\s*",
            re.IGNORECASE,
        )
        normalized = prefix.sub("", title, count=1).strip()
        if not normalized:
            return title
        return normalized[:1].upper() + normalized[1:]
    if recipe.recipe_id == "illustrated_mini_guide":
        label = _knowledge_type_label(item.type, item.language)
        return f"{label}: {item.title}"
    return item.title


def _knowledge_type_label(item_type: KnowledgeType, language: str) -> str:
    if language.casefold().startswith("ru"):
        return {
            KnowledgeType.FACT: "\u0424\u0430\u043a\u0442",
            KnowledgeType.EVENT: "\u0421\u043e\u0431\u044b\u0442\u0438\u0435",
            KnowledgeType.PERSON: "\u041f\u0435\u0440\u0441\u043e\u043d\u0430",
            KnowledgeType.PLACE: "\u041c\u0435\u0441\u0442\u043e",
            KnowledgeType.CONCEPT: "\u041f\u043e\u043d\u044f\u0442\u0438\u0435",
            KnowledgeType.CAUSE_EFFECT: "\u041f\u0440\u0438\u0447\u0438\u043d\u0430 \u0438 \u0441\u043b\u0435\u0434\u0441\u0442\u0432\u0438\u0435",
            KnowledgeType.DEFINITION: "\u041e\u043f\u0440\u0435\u0434\u0435\u043b\u0435\u043d\u0438\u0435",
            KnowledgeType.PERIOD: "\u041f\u0435\u0440\u0438\u043e\u0434",
            KnowledgeType.VISUAL_CANDIDATE: "\u0418\u043b\u043b\u044e\u0441\u0442\u0440\u0430\u0446\u0438\u044f",
        }.get(item_type, "\u041a\u043e\u043d\u0442\u0435\u043a\u0441\u0442")
    return item_type.value.replace("_", " ").title()


def _round_robin_types(
    candidates: list[Any],
    knowledge_types: tuple[KnowledgeType, ...],
) -> list[Any]:
    groups = {
        item_type: [item for item in candidates if item.type == item_type]
        for item_type in knowledge_types
    }
    ordered: list[Any] = []
    while any(groups.values()):
        for item_type in knowledge_types:
            if groups[item_type]:
                ordered.append(groups[item_type].pop(0))
    return ordered


def _formats(profiles: tuple[str, ...]) -> tuple[str, ...]:
    values: list[str] = []
    for profile in profiles:
        value = "PNG" if profile.endswith("PNG") else "PDF" if "PDF" in profile else "ZIP"
        if value not in values:
            values.append(value)
    return tuple(values)


def _contents(
    language: str,
    count: int,
    profiles: tuple[str, ...],
) -> tuple[str, ...]:
    russian = language.casefold().startswith("ru")
    labels = {
        "A4_PDF": "PDF A4",
        "US_LETTER_PDF": "PDF US Letter",
        "INDIVIDUAL_PNG": (
            "\u041e\u0442\u0434\u0435\u043b\u044c\u043d\u044b\u0435 PNG-\u043a\u0430\u0440\u0442\u043e\u0447\u043a\u0438"
            if russian
            else "Individual PNG cards"
        ),
        "PREVIEW_PNG": (
            "PNG-\u043f\u0440\u0435\u0434\u043f\u0440\u043e\u0441\u043c\u043e\u0442\u0440"
            if russian
            else "Print preview PNG"
        ),
        "ZIP": "ZIP",
    }
    first = (
        f"\u042d\u043b\u0435\u043c\u0435\u043d\u0442\u043e\u0432 \u0441\u043e\u0434\u0435\u0440\u0436\u0430\u043d\u0438\u044f: {count}"
        if russian
        else f"{count} content items"
    )
    return (first, *(labels.get(profile, profile) for profile in profiles))


def _listing_copy(
    language: str,
    recipe_name: str,
    count: int,
) -> tuple[str, str, str, str, str]:
    if language.casefold().startswith("ru"):
        return (
            f"\u041f\u0435\u0447\u0430\u0442\u043d\u044b\u0439 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b {recipe_name} \u0441 {count} \u043f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u043c\u0438 \u044d\u043b\u0435\u043c\u0435\u043d\u0442\u0430\u043c\u0438 \u0438\u0437 \u043f\u0440\u043e\u0435\u043a\u0442\u0430 ToYouGen. \u0410\u0440\u0445\u0438\u0432 \u0441\u043e\u0434\u0435\u0440\u0436\u0438\u0442 \u043f\u043e\u043d\u044f\u0442\u043d\u043e \u043d\u0430\u0437\u0432\u0430\u043d\u043d\u044b\u0435 \u0444\u0430\u0439\u043b\u044b \u0438 \u0438\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u044e \u043f\u043e \u043f\u0435\u0447\u0430\u0442\u0438.",
            f"\u041f\u0435\u0447\u0430\u0442\u043d\u044b\u0439 {recipe_name}: {count} \u044d\u043b\u0435\u043c\u0435\u043d\u0442\u043e\u0432.",
            "\u041e\u0442\u043a\u0440\u043e\u0439\u0442\u0435 PDF \u0438 \u043f\u0435\u0447\u0430\u0442\u0430\u0439\u0442\u0435 \u0432 \u0438\u0441\u0445\u043e\u0434\u043d\u043e\u043c \u0440\u0430\u0437\u043c\u0435\u0440\u0435. \u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0444\u0430\u0439\u043b A4 \u0438\u043b\u0438 Letter \u043f\u043e\u0434 \u0432\u0430\u0448\u0443 \u0431\u0443\u043c\u0430\u0433\u0443. \u0426\u0432\u0435\u0442\u0430 sRGB \u043f\u0440\u0435\u0434\u043d\u0430\u0437\u043d\u0430\u0447\u0435\u043d\u044b \u0434\u043b\u044f \u0434\u043e\u043c\u0430\u0448\u043d\u0435\u0439 \u043f\u0435\u0447\u0430\u0442\u0438.",
            "\u0422\u043e\u043b\u044c\u043a\u043e \u0446\u0438\u0444\u0440\u043e\u0432\u0430\u044f \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0430. \u041f\u0435\u0440\u0435\u0434 \u043f\u0443\u0431\u043b\u0438\u043a\u0430\u0446\u0438\u0435\u0439 \u043f\u0440\u043e\u0432\u0435\u0440\u044c\u0442\u0435 \u043f\u0440\u0430\u0432\u0438\u043b\u0430 \u043c\u0430\u0440\u043a\u0435\u0442\u043f\u043b\u0435\u0439\u0441\u0430 \u0438 \u043f\u0440\u0430\u0432\u0430 \u0438\u0437 \u043f\u0430\u043a\u0435\u0442\u0430.",
            "\u041c\u0430\u0442\u0435\u0440\u0438\u0430\u043b \u0434\u0435\u0442\u0435\u0440\u043c\u0438\u043d\u0438\u0440\u043e\u0432\u0430\u043d\u043d\u043e \u0441\u043e\u0437\u0434\u0430\u043d \u0438\u0437 \u043f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0445 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u043e\u0432 \u043f\u0440\u043e\u0435\u043a\u0442\u0430.",
        )
    return (
        f"A printable {recipe_name.lower()} with {count} reviewed content items "
        "derived from a ToYouGen project. The download includes clearly named "
        "customer files and printing instructions.",
        f"Printable {recipe_name.lower()} with {count} items.",
        "Open the PDF and print at actual size. Use the page-size file that matches "
        "your paper. Colors are sRGB and intended for home printing.",
        "Digital download only. Review your marketplace license and the included "
        "rights notes before publishing or redistributing.",
        "Deterministically derived from reviewed project material.",
    )
