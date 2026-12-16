"""Coordinate product design, rights checks and versioned marketplace rules."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from core.domain.repurpose import (
    AudienceProfile,
    DigitalProductEngineState,
    KnowledgeNodeState,
    KnowledgeRelation,
    ProductDependency,
    ProductLine,
    ProductOverride,
    ProductVariant,
    RightsStatus,
    UsageRights,
    canonical_sha256,
)
from core.domain.repurpose.recipes import get_design_template, get_marketplace_profile
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


ENGINE_MIGRATOR_VERSION = "digital-product-engine-migrator/2"


class DigitalProductEngineService:
    """Reconcile and persist the additive Step 24 graph without rewriting v1 history."""

    def __init__(
        self,
        *,
        store: RepurposeStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def get_state(self, topic_id: str, *, reconcile: bool = True) -> DigitalProductEngineState:
        saved = self.store.load_engine_state(topic_id)
        if not reconcile and saved is not None:
            return saved
        state = self._reconcile(topic_id, saved)
        if saved is None or saved.to_dict() != state.to_dict():
            self.store.save_engine_state(state)
        return state

    def add_relation(
        self,
        topic_id: str,
        relation: KnowledgeRelation,
    ) -> DigitalProductEngineState:
        state = self.get_state(topic_id)
        if relation.source_knowledge_id not in {item.knowledge_id for item in state.knowledge_nodes}:
            raise ValidationError("relation source knowledge does not exist")
        if relation.target_knowledge_id not in {item.knowledge_id for item in state.knowledge_nodes}:
            raise ValidationError("relation target knowledge does not exist")
        relations = tuple(
            sorted(
                (*[item for item in state.relations if item.relation_id != relation.relation_id], relation),
                key=lambda item: item.relation_id,
            )
        )
        updated = replace(state, relations=relations, updated_at=self._now())
        self.store.save_engine_state(updated)
        return updated

    def create_variant(
        self,
        topic_id: str,
        product_id: str,
        *,
        base_revision_id: str | None = None,
        language: str = "en",
        page_size: str = "A4",
        content_count: int | None = None,
        audience: str = "general",
        theme_id: str | None = None,
        density: str = "comfortable",
        marketplace_profile: str = "etsy-local-v1",
        overrides: Iterable[ProductOverride] = (),
        options: dict[str, Any] | None = None,
    ) -> ProductVariant:
        state = self.get_state(topic_id)
        record = self.store.load_product_record(topic_id, product_id)
        revision_id = base_revision_id or record.current_revision_id
        if revision_id not in record.revision_ids:
            raise ValidationError("variant base revision does not belong to product")
        revision = self.store.load_product_revision(topic_id, product_id, revision_id)
        enabled_count = sum(slot.enabled for slot in revision.content_slots)
        resolved_count = content_count if content_count is not None else enabled_count
        master_language = (
            "ru" if revision.language.casefold().startswith("ru") else "en"
        )
        if language != master_language:
            raise ValidationError(
                "cross-language variants require a translated master product"
            )
        if resolved_count > enabled_count:
            raise ValidationError(
                "variant content_count cannot exceed enabled master content"
            )
        resolved_theme = theme_id or revision.design.template_id
        get_design_template(resolved_theme)
        get_marketplace_profile_by_version(marketplace_profile)
        resolved_options = dict(options or {})
        self._validate_variant_options(
            recipe_id=revision.recipe_id,
            content_count=resolved_count,
            options=resolved_options,
        )
        override_values = tuple(overrides)
        known_knowledge = {slot.knowledge_id for slot in revision.content_slots}
        if any(item.knowledge_id not in known_knowledge for item in override_values):
            raise ValidationError("product override must target bound product knowledge")
        identity = canonical_sha256(
            {
                "product_id": product_id,
                "base_revision_id": revision_id,
                "language": language,
                "page_size": page_size,
                "content_count": resolved_count,
                "audience": audience,
                "theme_id": resolved_theme,
                "density": density,
                "marketplace_profile": marketplace_profile,
                "overrides": [item.to_dict() for item in override_values],
                "options": resolved_options,
            }
        )[:16]
        variant = ProductVariant(
            variant_id=f"variant_{identity}",
            product_id=product_id,
            base_revision_id=revision_id,
            language=language,
            page_size=page_size,
            content_count=resolved_count,
            audience=AudienceProfile(audience),
            theme_id=resolved_theme,
            density=density,
            marketplace_profile=marketplace_profile,
            overrides=override_values,
            options=resolved_options,
        )
        variants = tuple(
            sorted(
                (*[item for item in state.variants if item.variant_id != variant.variant_id], variant),
                key=lambda item: item.variant_id,
            )
        )
        updated = replace(state, variants=variants, updated_at=self._now())
        self.store.save_engine_state(updated)
        return variant

    def create_product_line(
        self,
        topic_id: str,
        *,
        name: str,
        product_ids: Iterable[str],
        theme_id: str,
        audience: str,
    ) -> ProductLine:
        state = self.get_state(topic_id)
        identifiers = tuple(dict.fromkeys(product_ids))
        known = {item.product_id for item in self.store.list_product_records(topic_id)}
        if not identifiers or any(item not in known for item in identifiers):
            raise ValidationError("product line must contain known products")
        template = get_design_template(theme_id)
        snapshot = {
            "template_id": template.template_id,
            "template_version": template.version,
            "tokens": dict(template.tokens),
            "snapshot_sha256": canonical_sha256(template.to_dict()),
        }
        identity = canonical_sha256(
            {
                "topic_id": topic_id,
                "name": name,
                "product_ids": identifiers,
                "theme_id": theme_id,
                "audience": audience,
                "snapshot": snapshot,
            }
        )[:16]
        line = ProductLine(
            line_id=f"line_{identity}",
            topic_id=topic_id,
            name=name,
            product_ids=identifiers,
            theme_id=theme_id,
            audience=AudienceProfile(audience),
            effective_design_snapshot=snapshot,
            created_at=self._now(),
        )
        lines = tuple(
            sorted(
                (*[item for item in state.product_lines if item.line_id != line.line_id], line),
                key=lambda item: item.line_id,
            )
        )
        updated = replace(state, product_lines=lines, updated_at=self._now())
        self.store.save_engine_state(updated)
        return line

    def stale_products(self, topic_id: str) -> dict[str, tuple[str, ...]]:
        """Return only consumers whose exact source hash or revision no longer matches."""
        state = self.get_state(topic_id)
        catalog = self.store.load_current_catalog(topic_id)
        knowledge_hashes = {
            item.knowledge_id: canonical_sha256(item.to_dict()) for item in catalog.items
        }
        records = {item.product_id: item for item in self.store.list_product_records(topic_id)}
        reasons: dict[str, list[str]] = {}
        for edge in state.dependencies:
            stale = False
            if edge.dependency_type == "knowledge":
                stale = knowledge_hashes.get(edge.source_id) != edge.source_sha256
            elif edge.dependency_type == "product_revision":
                record = records.get(edge.source_id)
                stale = record is None or record.current_revision_id != edge.source_revision_id
            if stale:
                reasons.setdefault(edge.consumer_product_id, []).append(edge.dependency_id)
        return {key: tuple(sorted(value)) for key, value in sorted(reasons.items())}

    def _reconcile(
        self,
        topic_id: str,
        saved: DigitalProductEngineState | None,
    ) -> DigitalProductEngineState:
        try:
            catalog = self.store.load_current_catalog(topic_id)
        except FileNotFoundError:
            return saved or DigitalProductEngineState(topic_id=topic_id, updated_at=self._now())
        previous = {item.knowledge_id: item for item in (saved.knowledge_nodes if saved else ())}
        products = self.store.list_product_records(topic_id)
        revisions = {
            record.product_id: self.store.load_product_revision(
                topic_id, record.product_id, record.current_revision_id
            )
            for record in products
        }
        usages: dict[str, set[str]] = {}
        for product_id, revision in revisions.items():
            for slot in revision.content_slots:
                usages.setdefault(slot.knowledge_id, set()).add(product_id)
        current_ids: set[str] = set()
        nodes: list[KnowledgeNodeState] = []
        for item in catalog.items:
            current_ids.add(item.knowledge_id)
            digest = canonical_sha256(item.to_dict())
            old = previous.get(item.knowledge_id)
            revision_number = (
                old.revision_number
                if old is not None and old.content_sha256 == digest
                else (old.revision_number + 1 if old is not None else 1)
            )
            nodes.append(
                KnowledgeNodeState(
                    knowledge_id=item.knowledge_id,
                    knowledge_type=item.type,
                    revision_number=revision_number,
                    is_current=True,
                    content_sha256=digest,
                    rights=old.rights if old else _rights_from_metadata(item.metadata),
                    product_usage_ids=tuple(sorted(usages.get(item.knowledge_id, set()))),
                )
            )
        for knowledge_id, old in previous.items():
            if knowledge_id not in current_ids:
                nodes.append(replace(old, is_current=False))
        dependencies = self._dependencies(revisions)
        known_products = set(revisions)
        known_revisions = {
            (record.product_id, revision_id)
            for record in products
            for revision_id in record.revision_ids
        }
        variants = tuple(
            item
            for item in (saved.variants if saved else ())
            if item.product_id in known_products
            and (item.product_id, item.base_revision_id) in known_revisions
        )
        lines = tuple(
            replace(item, product_ids=tuple(pid for pid in item.product_ids if pid in known_products))
            for item in (saved.product_lines if saved else ())
            if any(pid in known_products for pid in item.product_ids)
        )
        known_nodes = {item.knowledge_id for item in nodes}
        relations = tuple(
            item
            for item in (saved.relations if saved else ())
            if item.source_knowledge_id in known_nodes and item.target_knowledge_id in known_nodes
        )
        candidate = DigitalProductEngineState(
            topic_id=topic_id,
            updated_at=saved.updated_at if saved else self._now(),
            knowledge_catalog_revision_id=catalog.revision_id,
            knowledge_nodes=tuple(sorted(nodes, key=lambda item: item.knowledge_id)),
            relations=relations,
            variants=variants,
            product_lines=lines,
            dependencies=dependencies,
        )
        if saved is None:
            return candidate
        comparable_saved = replace(saved, updated_at=candidate.updated_at)
        if comparable_saved.to_dict() == candidate.to_dict():
            return saved
        return replace(candidate, updated_at=self._now())

    def _dependencies(self, revisions: dict[str, Any]) -> tuple[ProductDependency, ...]:
        values: list[ProductDependency] = []
        for product_id, revision in revisions.items():
            for slot in revision.content_slots:
                source_hash = str(slot.provenance.get("knowledge_snapshot_sha256") or "")
                if len(source_hash) != 64:
                    source_hash = canonical_sha256(
                        {
                            "knowledge_id": slot.knowledge_id,
                            "body": slot.original_body,
                            "provenance": slot.provenance,
                        }
                    )
                values.append(
                    ProductDependency(
                        dependency_id=f"dep_{canonical_sha256([product_id, slot.knowledge_id])[:16]}",
                        consumer_product_id=product_id,
                        dependency_type="knowledge",
                        source_id=slot.knowledge_id,
                        source_revision_id=revision.knowledge_catalog_revision_id,
                        source_sha256=source_hash,
                    )
                )
            for member in revision.member_revisions:
                member_revision = self.store.load_product_revision(
                    revision.topic_id, member["product_id"], member["revision_id"]
                )
                values.append(
                    ProductDependency(
                        dependency_id=f"dep_{canonical_sha256([product_id, member['product_id']])[:16]}",
                        consumer_product_id=product_id,
                        dependency_type="product_revision",
                        source_id=member["product_id"],
                        source_revision_id=member["revision_id"],
                        source_sha256=member_revision.revision_sha256,
                    )
                )
        return tuple(sorted(values, key=lambda item: item.dependency_id))

    def _validate_variant_options(
        self,
        *,
        recipe_id: str,
        content_count: int,
        options: dict[str, Any],
    ) -> None:
        if recipe_id == "fact_card_set":
            if content_count not in {12, 18, 24} and not 4 <= content_count <= 48:
                raise ValidationError("card count must be 12, 18, 24, or a safe custom count")
            mode = str(options.get("card_mode") or "front_only")
            if mode not in {"front_only", "front_back", "individual_cards"}:
                raise ValidationError("card mode is invalid")
            ordering = str(options.get("ordering") or "master")
            if ordering not in {"master", "title", "chronological"}:
                raise ValidationError("card ordering is invalid")
        if recipe_id == "timeline_poster":
            if not 8 <= content_count <= 20:
                raise ValidationError("timeline count must be between 8 and 20")
            layout = str(options.get("timeline_layout") or "vertical_timeline")
            if layout not in {
                "vertical_timeline",
                "horizontal_timeline",
                "museum_timeline",
            }:
                raise ValidationError("timeline layout is invalid")

    def _now(self) -> str:
        return self.clock().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _rights_from_metadata(metadata: dict[str, Any]) -> UsageRights:
    value = metadata.get("rights")
    if not isinstance(value, dict):
        return UsageRights()
    try:
        return UsageRights(
            status=RightsStatus(str(value.get("status") or "unknown")),
            license_name=str(value.get("license_name") or ""),
            source_url=str(value.get("source_url") or ""),
            commercial_use=bool(value.get("commercial_use", False)),
            derivatives_allowed=bool(value.get("derivatives_allowed", False)),
            attribution=str(value.get("attribution") or ""),
            reviewed_at=str(value["reviewed_at"]) if value.get("reviewed_at") else None,
        )
    except (TypeError, ValueError):
        return UsageRights()


def get_marketplace_profile_by_version(profile_version: str) -> None:
    if profile_version == "etsy-local-v1":
        get_marketplace_profile("etsy", profile_version)
        return
    if profile_version == "generic-local-v1":
        get_marketplace_profile("generic", profile_version)
        return
    raise ValidationError(f"marketplace profile version not found: {profile_version}")
