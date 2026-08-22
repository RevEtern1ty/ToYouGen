from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    ProductRecipe,
    VerificationStatus,
)
from core.domain.repurpose.recipes import RECIPES


RECOMMENDATION_RULE_VERSION = "repurpose-recommendations/1"


class RecommendationService:
    """Explainable deterministic product-fit rules."""

    def recommend(
        self,
        catalog: KnowledgeCatalogRevision,
        *,
        approved_script: bool,
        reusable_visual_count: int,
        approved_products: int = 0,
    ) -> list[dict[str, Any]]:
        verified = Counter(
            item.type.value
            for item in catalog.items
            if item.verification_status
            in {VerificationStatus.VERIFIED, VerificationStatus.OVERRIDDEN}
            and item.approval_status != "rejected"
            and not item.stale
        )
        candidates = Counter(
            item.type.value
            for item in catalog.items
            if item.approval_status != "rejected" and not item.stale
        )
        return [
            self._recommend_recipe(
                recipe,
                verified=verified,
                candidates=candidates,
                approved_script=approved_script,
                reusable_visual_count=reusable_visual_count,
                approved_products=approved_products,
            )
            for recipe in RECIPES.values()
        ]

    def _recommend_recipe(
        self,
        recipe: ProductRecipe,
        *,
        verified: Counter[str],
        candidates: Counter[str],
        approved_script: bool,
        reusable_visual_count: int,
        approved_products: int,
    ) -> dict[str, Any]:
        if recipe.family.value == "bundle":
            available = approved_products
            candidate_count = approved_products
            label = "approved products"
        else:
            allowed = [item.value for item in recipe.knowledge_types]
            available = sum(verified[item] for item in allowed)
            candidate_count = sum(candidates[item] for item in allowed)
            label = "/".join(allowed) + " items"
        reasons = [f"{available} verified {label} available"]
        reason_details: list[dict[str, Any]] = [
            {
                "code": "verified_items",
                "count": available,
                "label": label,
            }
        ]
        blockers: list[str] = []
        if recipe.requires_approved_script:
            reasons.append(
                "Approved script is available"
                if approved_script
                else "Approved script is required"
            )
            reason_details.append(
                {
                    "code": (
                        "approved_script_available"
                        if approved_script
                        else "approved_script_required"
                    )
                }
            )
            if not approved_script:
                blockers.append("approved_script")
        if recipe.family.value in {"card", "poster", "document"}:
            reasons.append(f"{reusable_visual_count} reusable visuals available")
            reason_details.append(
                {"code": "reusable_visuals", "count": reusable_visual_count}
            )
        if available >= recipe.recommended_items and not blockers:
            fit = "strong"
        elif available >= recipe.minimum_items and not blockers:
            fit = "good"
        elif candidate_count >= recipe.minimum_items and not blockers:
            fit = "weak"
            reasons.append(
                f"{candidate_count - available} additional candidates require review"
            )
            reason_details.append(
                {
                    "code": "candidates_require_review",
                    "count": candidate_count - available,
                }
            )
        else:
            fit = "unavailable"
            if available < recipe.minimum_items:
                blockers.append("minimum_items")
                reasons.append(
                    f"At least {recipe.minimum_items} verified {label} are required"
                )
                reason_details.append(
                    {
                        "code": "minimum_items_required",
                        "count": recipe.minimum_items,
                        "label": label,
                    }
                )
        return {
            "recipe_id": recipe.recipe_id,
            "recipe_version": recipe.recipe_version,
            "family": recipe.family.value,
            "display_name": recipe.display_name,
            "description": recipe.description,
            "fit": fit,
            "reasons": reasons,
            "reason_details": reason_details,
            "blockers": sorted(set(blockers)),
            "available_items": available,
            "candidate_items": candidate_count,
            "minimum_items": recipe.minimum_items,
            "recommended_items": recipe.recommended_items,
            "rule_version": RECOMMENDATION_RULE_VERSION,
        }


def rank_recommendations(values: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"strong": 0, "good": 1, "weak": 2, "unavailable": 3}
    return sorted(
        (dict(item) for item in values),
        key=lambda item: (order.get(str(item.get("fit")), 4), str(item.get("display_name"))),
    )
