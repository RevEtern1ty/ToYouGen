from __future__ import annotations

import re
from typing import Any, Iterable

from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    ListingDraft,
    OriginType,
    ProductContentSlot,
    ProductRecipe,
    VerificationStatus,
)


class ProductBuilderService:
    def build_slots(
        self,
        recipe: ProductRecipe,
        catalog: KnowledgeCatalogRevision,
        *,
        selected_knowledge_ids: Iterable[str] | None = None,
    ) -> tuple[ProductContentSlot, ...]:
        selected = set(selected_knowledge_ids or ())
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
        candidates = candidates[: recipe.recommended_items]
        return tuple(
            ProductContentSlot(
                slot_id=f"slot_{index:03d}",
                knowledge_id=item.knowledge_id,
                title=item.title,
                body=item.short_body,
                original_body=item.body,
                enabled=True,
                order=index,
                visual_revision_id=(item.visual_refs[0] if item.visual_refs else None),
                origin=OriginType.DETERMINISTIC,
                provenance={
                    "knowledge_id": item.knowledge_id,
                    "language": item.language,
                    "origin_hash": item.origin_hash,
                    "source_refs": list(item.source_refs),
                    "claim_refs": list(item.claim_refs),
                    "scene_refs": list(item.scene_refs),
                    "script_revision": item.script_revision,
                    "verification_status": item.verification_status.value,
                    "date_label": item.date_label,
                },
                answer=item.answer,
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
    ) -> ListingDraft:
        enabled = [slot for slot in slots if slot.enabled]
        formats = _formats(output_profiles)
        count = len(enabled)
        description = (
            f"A printable {recipe.display_name.lower()} with {count} reviewed content "
            "items derived from a ToYouGen project. The download includes clearly "
            "named customer files and printing instructions."
        )
        tags = _tags(product_title, recipe.display_name)
        contents = (
            f"{count} content items",
            *tuple(f"{profile.replace('_', ' ')} output" for profile in output_profiles),
        )
        return ListingDraft(
            title=product_title[:140],
            short_summary=f"Printable {recipe.display_name.lower()} with {count} items.",
            description=description,
            tags=tags,
            keywords=tags,
            contents=contents,
            file_formats=formats or ("PDF",),
            printing_instructions=(
                "Open the PDF and print at actual size. Use the page-size file that "
                "matches your paper. Colors are sRGB and intended for home printing."
            ),
            usage_notes=(
                "Digital download only. Review your marketplace license and the included "
                "rights notes before publishing or redistributing."
            ),
            ai_disclosure="Deterministically derived from reviewed project material.",
            origin=OriginType.DETERMINISTIC,
        )


def _tags(title: str, recipe_name: str) -> tuple[str, ...]:
    words = re.findall(r"[A-Za-z0-9]+", f"{title} {recipe_name}".casefold())
    values: list[str] = []
    for value in (
        recipe_name.casefold(),
        "printable",
        "digital download",
        "learning resource",
        *words,
    ):
        compact = " ".join(value.split())[:20].strip()
        if compact and compact not in values:
            values.append(compact)
    return tuple(values[:13])


def _formats(profiles: tuple[str, ...]) -> tuple[str, ...]:
    values: list[str] = []
    for profile in profiles:
        value = "PNG" if profile.endswith("PNG") else "PDF" if "PDF" in profile else "ZIP"
        if value not in values:
            values.append(value)
    return tuple(values)
