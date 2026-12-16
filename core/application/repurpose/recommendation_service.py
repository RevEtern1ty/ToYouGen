"""Rank product suggestions against the knowledge available in a project."""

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
OPPORTUNITY_RULE_VERSION = "product-opportunity-engine/2"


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
        dated = Counter(
            item.type.value
            for item in catalog.items
            if item.date_label
            and item.approval_status != "rejected"
            and not item.stale
        )
        answered = sum(
            item.type.value == "question"
            and bool(item.answer)
            and item.approval_status != "rejected"
            and not item.stale
            for item in catalog.items
        )
        return [
            self._recommend_recipe(
                recipe,
                verified=verified,
                candidates=candidates,
                approved_script=approved_script,
                reusable_visual_count=reusable_visual_count,
                approved_products=approved_products,
                dated=dated,
                answered=answered,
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
        dated: Counter[str],
        answered: int,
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
        missing_inputs: list[dict[str, Any]] = []
        applied_defaults: list[dict[str, Any]] = [
            {"code": "audience_default", "value": "general"},
            {"code": "quality_mode_default", "value": "production"},
            {"code": "theme_default", "value": recipe.default_design_template},
        ]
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
        if available < recipe.minimum_items:
            shortfall = recipe.minimum_items - available
            blockers.append("minimum_items")
            missing_inputs.append(
                {
                    "code": "minimum_items_missing",
                    "count": shortfall,
                    "label": label,
                }
            )
            reasons.append(f"{shortfall} additional verified {label} are required")
            reason_details.append(
                {
                    "code": "minimum_items_required",
                    "count": recipe.minimum_items,
                    "label": label,
                }
            )
        review_count = max(0, candidate_count - available)
        if review_count:
            reasons.append(f"{review_count} additional candidates require review")
            reason_details.append(
                {"code": "candidates_require_review", "count": review_count}
            )

        dimensions = self._score_dimensions(
            recipe,
            available=available,
            candidate_count=candidate_count,
            approved_script=approved_script,
            reusable_visual_count=reusable_visual_count,
            dated=dated,
            answered=answered,
        )
        score = sum(item["score"] for item in dimensions)
        if recipe.family.value == "bundle" and approved_products == 0:
            blockers.append("approved_products")
        if recipe.family.value != "bundle" and candidate_count == 0:
            blockers.append("source_content")
        status = _opportunity_status(score, blockers)

        # Keep the Step 23 fit field as a compatibility adapter for the existing UI.
        # It is not the Step 24 opportunity decision.
        compatibility_minimum = {
            "fact_card_set": 4,
            "timeline_poster": 4,
            "illustrated_mini_guide": 4,
            "quiz_worksheet_pack": 4,
        }.get(recipe.recipe_id, recipe.minimum_items)
        if blockers:
            fit = "unavailable"
        elif available >= compatibility_minimum:
            fit = "strong"
        elif candidate_count >= compatibility_minimum:
            fit = "weak"
        else:
            fit = "weak"
        return {
            "recipe_id": recipe.recipe_id,
            "recipe_version": recipe.recipe_version,
            "family": recipe.family.value,
            "display_name": recipe.display_name,
            "description": recipe.description,
            "fit": fit,
            "status": status,
            "status_label": status.title(),
            "score": score,
            "score_dimensions": dimensions,
            "reasons": reasons,
            "reason_details": reason_details,
            "blockers": sorted(set(blockers)),
            "missing_inputs": missing_inputs,
            "applied_defaults": applied_defaults,
            "available_items": available,
            "candidate_items": candidate_count,
            "minimum_items": recipe.minimum_items,
            "recommended_items": recipe.recommended_items,
            "rule_version": RECOMMENDATION_RULE_VERSION,
            "opportunity_rule_version": OPPORTUNITY_RULE_VERSION,
            "sales_claim": False,
        }

    def _score_dimensions(
        self,
        recipe: ProductRecipe,
        *,
        available: int,
        candidate_count: int,
        approved_script: bool,
        reusable_visual_count: int,
        dated: Counter[str],
        answered: int,
    ) -> list[dict[str, Any]]:
        if recipe.family.value == "bundle":
            content_score = min(40, round(40 * available / max(1, recipe.recommended_items)))
        else:
            content_score = min(40, round(40 * available / max(1, recipe.recommended_items)))
        review_ratio = available / max(1, candidate_count)
        evidence_score = min(20, round(20 * review_ratio))
        if recipe.family.value in {"card", "poster", "document"}:
            visual_score = min(15, reusable_visual_count * 3)
        else:
            visual_score = 15
        structure_score = 10
        if recipe.recipe_id == "timeline_poster":
            eligible = max(1, available)
            dated_count = dated["event"] + dated["period"]
            structure_score = min(10, round(10 * dated_count / eligible))
        elif recipe.recipe_id in {"quiz_answer_key", "quiz_worksheet_pack"}:
            structure_score = min(10, round(10 * answered / max(1, available)))
        approval_score = 10 if (approved_script or not recipe.requires_approved_script) else 0
        return [
            {"code": "content_coverage", "score": content_score, "maximum": 40},
            {"code": "evidence_readiness", "score": evidence_score, "maximum": 20},
            {"code": "visual_readiness", "score": visual_score, "maximum": 15},
            {"code": "structural_readiness", "score": structure_score, "maximum": 10},
            {"code": "approved_source", "score": approval_score, "maximum": 10},
            {"code": "deterministic_defaults", "score": 5, "maximum": 5},
        ]


def rank_recommendations(values: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"excellent": 0, "strong": 1, "good": 2, "weak": 3, "blocked": 4}
    return sorted(
        (dict(item) for item in values),
        key=lambda item: (
            order.get(str(item.get("status")), 5),
            -int(item.get("score") or 0),
            str(item.get("display_name")),
        ),
    )


def _opportunity_status(score: int, blockers: list[str]) -> str:
    if blockers:
        return "blocked"
    if score >= 90:
        return "excellent"
    if score >= 75:
        return "strong"
    if score >= 60:
        return "good"
    return "weak"
