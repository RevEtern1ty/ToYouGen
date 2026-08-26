from __future__ import annotations

import math
from typing import Any

from core.domain.repurpose import (
    CompositionBlock,
    CompositionDocument,
    CompositionPage,
    LayoutFamily,
    ProductFamily,
    ProductRevision,
    ProductVariant,
    canonical_sha256,
)


COMPOSITION_ENGINE_VERSION = "repurpose-composition/2"


class CompositionService:
    """Build the immutable page decisions consumed by preview and final rendering."""

    def compose(
        self,
        revision: ProductRevision,
        *,
        width_px: int,
        height_px: int,
        profile: str,
        variant: ProductVariant | None = None,
    ) -> CompositionDocument:
        enabled = sorted(
            (item for item in revision.content_slots if item.enabled),
            key=lambda item: (item.order, item.slot_id),
        )
        if variant is not None:
            enabled = enabled[: variant.content_count]
            ordering = str(variant.options.get("ordering") or "master")
            if ordering == "title":
                enabled.sort(key=lambda item: (item.title.casefold(), item.slot_id))
            elif ordering == "chronological":
                enabled.sort(
                    key=lambda item: (
                        str(item.provenance.get("date_label") or "9999"),
                        item.slot_id,
                    )
                )
        pages: list[CompositionPage] = []
        decisions: list[dict[str, Any]] = [
            {
                "code": "composition.profile",
                "value": profile,
                "engine_version": COMPOSITION_ENGINE_VERSION,
            },
            {
                "code": "composition.order",
                "value": [item.slot_id for item in enabled],
            },
            {
                "code": "composition.theme",
                "value": variant.theme_id if variant else revision.design.template_id,
            },
        ]
        if revision.family == ProductFamily.CARD:
            pages.extend(self._cards(enabled, width_px, height_px, variant=variant))
            decisions.extend(
                (
                    {"code": "cards.per_sheet", "value": 4},
                    {"code": "cards.numbered", "value": True},
                    {"code": "cards.cut_margins", "value": True},
                    {"code": "cards.duplicates", "value": False},
                )
            )
        elif revision.family == ProductFamily.POSTER:
            pages.append(
                self._page(
                    1,
                    LayoutFamily.TIMELINE,
                    enabled,
                    width_px,
                    height_px,
                    mode=(
                        str(variant.options.get("timeline_layout"))
                        if variant and variant.options.get("timeline_layout")
                        else "vertical_timeline"
                    ),
                    variant=variant,
                )
            )
            undated = [item.slot_id for item in enabled if not item.provenance.get("date_label")]
            decisions.extend(
                (
                    {"code": "timeline.chronological", "value": True},
                    {"code": "timeline.undated", "value": undated},
                    {"code": "timeline.omitted", "value": []},
                )
            )
        elif revision.family == ProductFamily.DOCUMENT:
            pages.append(
                CompositionPage(
                    page_id="page_001",
                    layout_family=LayoutFamily.COVER,
                    blocks=(
                        CompositionBlock(
                            "cover_title",
                            "cover",
                            (),
                            revision.listing.short_summary,
                            None,
                        ),
                    ),
                    width_px=width_px,
                    height_px=height_px,
                    page_number=1,
                    options={
                        "mode": "cover",
                        "audience": variant.audience.value if variant else "general",
                        "density": variant.density if variant else revision.design.text_density,
                        "language": variant.language if variant else revision.language,
                    },
                )
            )
            for index, slot in enumerate(enabled, start=2):
                pages.append(
                    self._page(
                        index,
                        LayoutFamily.GUIDE_PAGE,
                        [slot],
                        width_px,
                        height_px,
                        mode=_guide_section(slot),
                        variant=variant,
                    )
                )
            decisions.extend(
                (
                    {"code": "guide.cover", "value": True},
                    {"code": "guide.source_section", "value": True},
                    {"code": "guide.orphans", "value": []},
                    {"code": "guide.duplicate_sections", "value": []},
                )
            )
        elif revision.family == ProductFamily.ACTIVITY:
            pages.append(
                self._page(
                    1,
                    LayoutFamily.WORKSHEET,
                    enabled,
                    width_px,
                    height_px,
                    mode="quiz",
                    variant=variant,
                )
            )
            pages.append(
                self._page(
                    2,
                    LayoutFamily.WORKSHEET,
                    enabled,
                    width_px,
                    height_px,
                    mode="answer_key",
                    variant=variant,
                )
            )
            if revision.recipe_id == "quiz_worksheet_pack":
                pages.append(
                    self._page(
                        3,
                        LayoutFamily.WORKSHEET,
                        enabled,
                        width_px,
                        height_px,
                        mode="matching_worksheet",
                        variant=variant,
                    )
                )
            decisions.extend(
                (
                    {"code": "activity.answer_key", "value": True},
                    {
                        "code": "activity.worksheet",
                        "value": revision.recipe_id == "quiz_worksheet_pack",
                    },
                )
            )
        else:
            pages.append(
                self._page(
                    1,
                    LayoutFamily.COVER,
                    enabled,
                    width_px,
                    height_px,
                    mode="bundle",
                    variant=variant,
                )
            )

        variant_id = variant.variant_id if variant else "default"
        identity = canonical_sha256(
            {
                "revision_sha256": revision.revision_sha256,
                "variant_id": variant_id,
                "profile": profile,
                "width_px": width_px,
                "height_px": height_px,
                "engine_version": COMPOSITION_ENGINE_VERSION,
            }
        )[:16]
        return CompositionDocument(
            composition_id=f"composition_{identity}",
            product_id=revision.product_id,
            revision_id=revision.revision_id,
            variant_id=variant_id,
            theme_id=variant.theme_id if variant else revision.design.template_id,
            pages=tuple(pages),
            decisions=tuple(decisions),
        )

    def _cards(
        self,
        slots: list[Any],
        width_px: int,
        height_px: int,
        *,
        variant: ProductVariant | None,
    ) -> list[CompositionPage]:
        pages: list[CompositionPage] = []
        card_mode = str(variant.options.get("card_mode") or "front_only") if variant else "front_only"
        sheet_count = max(1, math.ceil(len(slots) / 4))
        page_number = 1
        for index in range(sheet_count):
            group = slots[index * 4 : index * 4 + 4]
            pages.append(
                self._page(
                    page_number,
                    LayoutFamily.CARD_GRID,
                    group,
                    width_px,
                    height_px,
                    mode="card_front",
                    variant=variant,
                    number_offset=index * 4,
                )
            )
            page_number += 1
            if card_mode == "front_back":
                pages.append(
                    self._page(
                        page_number,
                        LayoutFamily.CARD_GRID,
                        group,
                        width_px,
                        height_px,
                        mode="card_back",
                        variant=variant,
                        number_offset=index * 4,
                    )
                )
                page_number += 1
        return pages

    def _page(
        self,
        number: int,
        family: LayoutFamily,
        slots: list[Any],
        width_px: int,
        height_px: int,
        *,
        mode: str,
        variant: ProductVariant | None,
        number_offset: int = 0,
    ) -> CompositionPage:
        overrides = {
            (item.knowledge_id, item.field): item.value
            for item in (variant.overrides if variant else ())
        }
        return CompositionPage(
            page_id=f"page_{number:03d}",
            layout_family=family,
            blocks=tuple(
                CompositionBlock(
                    block_id=f"block_{number:03d}_{index:03d}",
                    kind=mode,
                    source_ids=(slot.slot_id, slot.knowledge_id),
                    text=_block_text(slot, mode, overrides),
                    visual_revision_id=slot.visual_revision_id,
                    options={
                        "title": (
                            "Evidence & notes"
                            if mode == "card_back"
                            else overrides.get((slot.knowledge_id, "title"), slot.title)
                        ),
                        "answer": overrides.get((slot.knowledge_id, "answer"), slot.answer),
                        "caption": overrides.get((slot.knowledge_id, "caption"), ""),
                        "number": number_offset + index,
                        "date_label": overrides.get(
                            (slot.knowledge_id, "date_label"),
                            slot.provenance.get("date_label"),
                        ),
                        "source_refs": list(slot.provenance.get("source_refs") or []),
                    },
                )
                for index, slot in enumerate(slots, start=1)
            ),
            width_px=width_px,
            height_px=height_px,
            page_number=number,
            options={
                "mode": mode,
                "audience": variant.audience.value if variant else "general",
                "density": variant.density if variant else "comfortable",
                "language": variant.language if variant else "",
            },
        )


def _guide_section(slot: Any) -> str:
    item_type = str(slot.provenance.get("knowledge_type") or "fact")
    return {
        "person": "people",
        "event": "events",
        "period": "timeline",
        "cause_effect": "cause_effect",
        "definition": "glossary",
        "visual_candidate": "visuals",
    }.get(item_type, "context")


def _block_text(
    slot: Any,
    mode: str,
    overrides: dict[tuple[str, str], str],
) -> str:
    if mode == "card_back":
        sources = list(slot.provenance.get("source_refs") or [])
        claims = list(slot.provenance.get("claim_refs") or [])
        answer = slot.answer or ""
        values = [
            f"Sources: {', '.join(sources) if sources else 'Review required'}",
            f"Claims: {', '.join(claims) if claims else 'None'}",
        ]
        if answer:
            values.append(f"Answer: {answer}")
        return "\n".join(values)
    return overrides.get((slot.knowledge_id, "body"), slot.body)
