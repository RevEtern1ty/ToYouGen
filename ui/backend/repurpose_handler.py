"""Route project knowledge and digital product requests to Repurpose Studio."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.application.repurpose.command_service import (
    RepurposeCommand,
    RepurposeCommandService,
)
from exceptions.validation import ValidationError


REPURPOSE_ACTIONS = frozenset(
    {
        "repurpose_overview",
        "repurpose_analyze",
        "repurpose_knowledge",
        "repurpose_knowledge_add",
        "repurpose_knowledge_review",
        "repurpose_recommendations",
        "repurpose_recipes",
        "repurpose_products",
        "repurpose_product_create",
        "repurpose_product",
        "repurpose_product_update",
        "repurpose_product_duplicate",
        "repurpose_product_validate",
        "repurpose_product_approve",
        "repurpose_product_preview",
        "repurpose_product_render",
        "repurpose_product_export",
        "repurpose_product_exports",
        "repurpose_collections",
        "repurpose_collection_create",
        "repurpose_bundle_create",
        "repurpose_engine",
        "repurpose_relation_upsert",
        "repurpose_variant_create",
        "repurpose_product_line_create",
        "repurpose_product_health",
    }
)


class RepurposeHandler:
    """Thin HTTP translation adapter for canonical Repurpose commands."""

    def __init__(self, service: RepurposeCommandService) -> None:
        self.service = service

    def execute(
        self,
        action: str,
        *,
        topic_id: str,
        params: dict[str, str],
        query: dict[str, list[str]],
        body_loader: Callable[[], dict[str, Any]],
    ) -> tuple[dict[str, Any], int]:
        if action not in REPURPOSE_ACTIONS:
            raise ValidationError(f"unsupported repurpose HTTP action: {action}")
        name, payload = self._translate(
            action, params=params, query=query, body_loader=body_loader
        )
        result = self.service.execute(
            RepurposeCommand(name=name, topic_id=topic_id, payload=payload)
        )
        return dict(result.payload), result.http_status

    @staticmethod
    def _translate(
        action: str,
        *,
        params: dict[str, str],
        query: dict[str, list[str]],
        body_loader: Callable[[], dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        direct = {
            "repurpose_overview": "overview.get",
            "repurpose_analyze": "knowledge.analyze",
            "repurpose_recommendations": "recommendations.get",
            "repurpose_recipes": "recipes.list",
            "repurpose_product_create": "products.create",
            "repurpose_collection_create": "collections.create",
            "repurpose_bundle_create": "bundles.create",
            "repurpose_relation_upsert": "knowledge.relations.upsert",
            "repurpose_product_line_create": "product_lines.create",
        }
        if action in direct:
            return direct[action], body_loader() if action not in {"repurpose_overview", "repurpose_recommendations", "repurpose_recipes"} else {}
        if action == "repurpose_knowledge":
            return "knowledge.list", _query_payload(
                query,
                {"item_type", "review_state", "query", "offset", "limit"},
            )
        if action == "repurpose_engine":
            return "engine.get", {}
        if action == "repurpose_knowledge_add":
            return "knowledge.add", body_loader()
        if action == "repurpose_knowledge_review":
            return "knowledge.review", {**body_loader(), "knowledge_id": params["knowledge_id"]}
        if action == "repurpose_products":
            return "products.list", _query_payload(query, {"family", "status", "collection_id"})
        if action == "repurpose_product":
            return "products.get", {
                "product_id": params["product_id"],
                **_query_payload(query, {"revision_id"}),
            }
        if action == "repurpose_product_update":
            return "products.update", {**body_loader(), "product_id": params["product_id"]}
        if action == "repurpose_variant_create":
            return "variants.create", {
                **body_loader(),
                "product_id": params["product_id"],
            }
        operations = {
            "repurpose_product_duplicate": "products.duplicate",
            "repurpose_product_validate": "products.validate",
            "repurpose_product_approve": "products.approve",
            "repurpose_product_preview": "products.preview",
            "repurpose_product_render": "products.render",
            "repurpose_product_export": "products.export",
            "repurpose_product_health": "products.health",
        }
        if action in operations:
            return operations[action], {**body_loader(), "product_id": params["product_id"]}
        if action == "repurpose_product_exports":
            return "products.exports", {"product_id": params["product_id"]}
        if action == "repurpose_collections":
            return "collections.list", {}
        raise ValidationError(f"unsupported repurpose HTTP action: {action}")


def _query_payload(query: dict[str, list[str]], allowed: set[str]) -> dict[str, Any]:
    unknown = sorted(set(query) - allowed)
    if unknown:
        raise ValidationError(f"unknown repurpose query fields: {', '.join(unknown)}")
    values: dict[str, Any] = {}
    for key, entries in query.items():
        if len(entries) != 1:
            raise ValidationError(f"repurpose query field must occur once: {key}")
        value: Any = entries[0]
        if key in {"offset", "limit"}:
            try:
                value = int(value)
            except ValueError as exc:
                raise ValidationError(f"{key} must be an integer") from exc
        values[key] = value
    return values
