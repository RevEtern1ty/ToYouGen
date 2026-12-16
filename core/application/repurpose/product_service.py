"""Manage product revisions and their selected knowledge items."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping

from core.application.repurpose.builder_service import ProductBuilderService
from core.application.repurpose.ids import new_repurpose_id
from core.application.repurpose.knowledge_extractor import KnowledgeExtractor
from core.application.repurpose.marketplace import get_marketplace_adapter
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.repurpose import (
    CollectionPreset,
    DesignConfiguration,
    ListingDraft,
    OriginType,
    ProductContentSlot,
    ProductFamily,
    ProductRecord,
    ProductRevision,
    ProductStatus,
    VerificationStatus,
    canonical_sha256,
    get_design_template,
    get_recipe,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


PRODUCT_SERVICE_VERSION = "repurpose-products/1"


class ProductService:
    """Manage immutable product revisions and mutable current/approval pointers."""

    def __init__(
        self,
        *,
        store: RepurposeStore | None = None,
        extractor: KnowledgeExtractor | None = None,
        builder: ProductBuilderService | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.store = store or RepurposeStore()
        self.extractor = extractor or KnowledgeExtractor(store=self.store)
        self.builder = builder or ProductBuilderService()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory

    def create_product(
        self,
        topic_id: str,
        *,
        recipe_id: str,
        title: str | None = None,
        language: str | None = None,
        selected_knowledge_ids: Iterable[str] | None = None,
        collection_id: str | None = None,
    ) -> dict[str, Any]:
        recipe = get_recipe(recipe_id)
        if recipe.family == ProductFamily.BUNDLE:
            raise ValidationError("use create_bundle for bundle recipes")
        catalog = self.store.load_current_catalog(topic_id)
        slots = self.builder.build_slots(
            recipe,
            catalog,
            selected_knowledge_ids=selected_knowledge_ids,
        )
        if len(slots) < recipe.minimum_items:
            raise ValidationError(
                f"{recipe.display_name} requires at least "
                f"{recipe.minimum_items} reviewed knowledge items"
            )
        context = self.extractor.current_context(topic_id)
        approved_script = bool(
            context.get("workspace", {})
            .get("final_script", {})
            .get("summary", {})
            .get("approved_revision_id")
            or context.get("upstream_bindings", {}).get("final_script_revision")
        )
        if recipe.requires_approved_script and not approved_script:
            raise ValidationError(
                f"{recipe.display_name} requires an approved final script"
            )
        collection = self._collection(topic_id, collection_id)
        product_id = self._new_id("product")
        revision_id = self._new_id("product_revision")
        now = _timestamp(self._clock())
        product_language = _required_language(
            language or _dominant_language(slots) or "und"
        )
        product_title = _required_title(
            title
            or _default_product_title(
                recipe.recipe_id,
                recipe.display_name,
                product_language,
                context,
            )
        )
        design = DesignConfiguration(
            template_id=(
                collection.design_template_id
                if collection
                else recipe.default_design_template
            ),
            footer=(collection.footer if collection else ""),
        )
        get_design_template(design.template_id)
        output_profiles = (
            _collection_output_profiles(recipe.supported_formats, collection)
            if collection
            else recipe.supported_formats
        )
        listing = self.builder.listing(
            product_title=product_title,
            recipe=recipe,
            slots=slots,
            output_profiles=output_profiles,
            language=product_language,
        )
        revision = ProductRevision(
            revision_id=revision_id,
            product_id=product_id,
            topic_id=topic_id,
            recipe_id=recipe.recipe_id,
            recipe_version=recipe.recipe_version,
            family=recipe.family,
            title=product_title,
            language=product_language,
            status=ProductStatus.NEEDS_REVIEW,
            parent_revision_id=None,
            created_at=now,
            knowledge_catalog_revision_id=catalog.revision_id,
            upstream_bindings=_product_bindings(catalog),
            content_slots=slots,
            design=design,
            output_profiles=output_profiles,
            listing=listing,
            rights_confirmations={},
            validation={},
            origin_metadata={
                "service_version": PRODUCT_SERVICE_VERSION,
                "recipe": f"{recipe.recipe_id}.v{recipe.recipe_version}",
                "creation_mode": "deterministic",
            },
            collection_id=collection_id,
        )
        record = ProductRecord(
            product_id=product_id,
            topic_id=topic_id,
            recipe_id=recipe.recipe_id,
            recipe_version=recipe.recipe_version,
            family=recipe.family,
            title=product_title,
            current_revision_id=revision_id,
            approved_revision_id=None,
            revision_ids=(revision_id,),
            export_ids=(),
            created_at=now,
            updated_at=now,
            collection_id=collection_id,
        )
        self.store.save_new_product(record, revision)
        log(
            "[REPURPOSE] product created | "
            f"Topic={topic_id} | Product={product_id} | Recipe={recipe.recipe_id} | "
            f"Slots={len(slots)}"
        )
        # The response describes the same catalog snapshot used to build the product.
        return self._product_payload(
            record,
            revision,
            include_revision=True,
            catalog=catalog,
            current_bindings=context.get("upstream_bindings"),
        )

    def create_bundle(
        self,
        topic_id: str,
        *,
        title: str,
        member_product_ids: Iterable[str],
        collection_id: str | None = None,
    ) -> dict[str, Any]:
        recipe = get_recipe("learning_pack_bundle")
        collection = self._collection(topic_id, collection_id)
        member_ids = tuple(dict.fromkeys(member_product_ids))
        if not recipe.minimum_items <= len(member_ids) <= recipe.recommended_items:
            raise ValidationError(
                f"bundle must contain {recipe.minimum_items}-{recipe.recommended_items} products"
            )
        members: list[dict[str, str]] = []
        languages: list[str] = []
        for product_id in member_ids:
            record = self.store.load_product_record(topic_id, product_id)
            if record.approved_revision_id != record.current_revision_id:
                raise ValidationError(f"bundle member is not currently approved: {product_id}")
            revision = self.store.load_product_revision(
                topic_id, product_id, record.current_revision_id
            )
            if self.product_is_stale(topic_id, revision):
                raise ValidationError(f"bundle member is stale: {product_id}")
            members.append(
                {"product_id": product_id, "revision_id": revision.revision_id}
            )
            languages.append(revision.language)
        catalog = self.store.load_current_catalog(topic_id)
        product_id = self._new_id("bundle")
        revision_id = self._new_id("product_revision")
        now = _timestamp(self._clock())
        bundle_title = _required_title(title)
        listing = self.builder.listing(
            product_title=bundle_title,
            recipe=recipe,
            slots=(),
            output_profiles=recipe.supported_formats,
            language=languages[0] if len(set(languages)) == 1 else "en",
        )
        revision = ProductRevision(
            revision_id=revision_id,
            product_id=product_id,
            topic_id=topic_id,
            recipe_id=recipe.recipe_id,
            recipe_version=recipe.recipe_version,
            family=recipe.family,
            title=bundle_title,
            language=languages[0] if len(set(languages)) == 1 else "mul",
            status=ProductStatus.NEEDS_REVIEW,
            parent_revision_id=None,
            created_at=now,
            knowledge_catalog_revision_id=catalog.revision_id,
            upstream_bindings=_product_bindings(catalog),
            content_slots=(),
            design=DesignConfiguration(
                template_id=(
                    collection.design_template_id
                    if collection
                    else recipe.default_design_template
                ),
                footer=(collection.footer if collection else ""),
            ),
            output_profiles=recipe.supported_formats,
            listing=listing,
            rights_confirmations={},
            validation={},
            origin_metadata={
                "service_version": PRODUCT_SERVICE_VERSION,
                "creation_mode": "bundle",
            },
            collection_id=collection_id,
            member_revisions=tuple(members),
        )
        record = ProductRecord(
            product_id=product_id,
            topic_id=topic_id,
            recipe_id=recipe.recipe_id,
            recipe_version=recipe.recipe_version,
            family=recipe.family,
            title=bundle_title,
            current_revision_id=revision_id,
            approved_revision_id=None,
            revision_ids=(revision_id,),
            export_ids=(),
            created_at=now,
            updated_at=now,
            collection_id=collection_id,
        )
        self.store.save_new_product(record, revision)
        return self.get_product(topic_id, product_id)

    def list_products(
        self,
        topic_id: str,
        *,
        family: str | None = None,
        status: str | None = None,
        collection_id: str | None = None,
    ) -> list[dict[str, Any]]:
        expected_family = ProductFamily(family) if family else None
        values: list[dict[str, Any]] = []
        try:
            catalog = self.store.load_current_catalog(topic_id)
            current_bindings = self.extractor.current_context(topic_id)[
                "upstream_bindings"
            ]
        except FileNotFoundError:
            catalog = None
            current_bindings = None
        for record in self.store.list_product_records(topic_id):
            if expected_family and record.family != expected_family:
                continue
            if collection_id and record.collection_id != collection_id:
                continue
            revision = self.store.load_product_revision(
                topic_id, record.product_id, record.current_revision_id
            )
            summary = self._product_payload(
                record,
                revision,
                include_revision=False,
                catalog=catalog,
                current_bindings=current_bindings,
            )
            if status and summary["effective_status"] != status:
                continue
            values.append(summary)
        return values

    def get_product(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str | None = None,
    ) -> dict[str, Any]:
        record = self.store.load_product_record(topic_id, product_id)
        selected_revision_id = revision_id or record.current_revision_id
        if selected_revision_id not in record.revision_ids:
            raise FileNotFoundError(f"product revision not found: {selected_revision_id}")
        revision = self.store.load_product_revision(
            topic_id, product_id, selected_revision_id
        )
        return self._product_payload(record, revision, include_revision=True)

    def update_product(
        self,
        topic_id: str,
        product_id: str,
        *,
        expected_revision_id: str,
        title: str | None = None,
        language: str | None = None,
        content_slots: list[Mapping[str, Any]] | None = None,
        design: Mapping[str, Any] | None = None,
        output_profiles: Iterable[str] | None = None,
        listing: Mapping[str, Any] | None = None,
        rights_confirmations: Mapping[str, bool] | None = None,
        collection_id: str | None = None,
    ) -> dict[str, Any]:
        record = self.store.load_product_record(topic_id, product_id)
        if record.current_revision_id != expected_revision_id:
            raise ArtifactConflictError("repurpose product changed since it was loaded")
        current = self.store.load_product_revision(
            topic_id, product_id, expected_revision_id
        )
        if current.family == ProductFamily.BUNDLE and content_slots is not None:
            raise ValidationError("bundle content is defined by immutable member revisions")
        updated_slots = (
            _updated_slots(current.content_slots, content_slots)
            if content_slots is not None
            else current.content_slots
        )
        selected_collection = (
            self._collection(topic_id, collection_id)
            if collection_id is not None
            else None
        )
        updated_design = (
            DesignConfiguration.from_dict(design)
            if design is not None
            else replace(
                current.design,
                template_id=selected_collection.design_template_id,
                footer=selected_collection.footer,
            )
            if selected_collection is not None
            else current.design
        )
        get_design_template(updated_design.template_id)
        updated_listing = (
            ListingDraft.from_dict(listing)
            if listing is not None
            else current.listing
        )
        if listing is not None:
            _validate_listing_edit(updated_listing)
        profiles = (
            _profiles(output_profiles)
            if output_profiles is not None
            else _collection_output_profiles(
                get_recipe(
                    current.recipe_id, current.recipe_version
                ).supported_formats,
                selected_collection,
            )
            if selected_collection is not None
            else current.output_profiles
        )
        recipe = get_recipe(current.recipe_id, current.recipe_version)
        unsupported = sorted(set(profiles) - set(recipe.supported_formats))
        if not profiles:
            raise ValidationError(
                "collection has no output profile supported by this recipe"
            )
        if unsupported:
            raise ValidationError(
                f"unsupported output profiles: {', '.join(unsupported)}"
            )
        now = _timestamp(self._clock())
        revision = replace(
            current,
            revision_id=self._new_id("product_revision"),
            parent_revision_id=current.revision_id,
            created_at=now,
            title=_required_title(title) if title is not None else current.title,
            language=(
                _required_language(language) if language is not None else current.language
            ),
            status=ProductStatus.NEEDS_REVIEW,
            content_slots=updated_slots,
            design=updated_design,
            output_profiles=profiles,
            listing=updated_listing,
            rights_confirmations=(
                _rights(rights_confirmations)
                if rights_confirmations is not None
                else current.rights_confirmations
            ),
            validation={},
            origin_metadata={
                **current.origin_metadata,
                "last_edit_mode": "human",
                "service_version": PRODUCT_SERVICE_VERSION,
            },
            collection_id=(
                collection_id if collection_id is not None else current.collection_id
            ),
            revision_sha256="",
        )
        updated_record = replace(
            record,
            title=revision.title,
            current_revision_id=revision.revision_id,
            revision_ids=(*record.revision_ids, revision.revision_id),
            updated_at=now,
            collection_id=revision.collection_id,
        )
        self.store.save_product_revision(
            updated_record,
            revision,
            expected_current_revision_id=expected_revision_id,
        )
        log(
            "[REPURPOSE] product revision saved | "
            f"Topic={topic_id} | Product={product_id} | Revision={revision.revision_id}"
        )
        return self.get_product(topic_id, product_id)

    def duplicate_product(
        self,
        topic_id: str,
        product_id: str,
        *,
        title: str | None = None,
    ) -> dict[str, Any]:
        source_record = self.store.load_product_record(topic_id, product_id)
        source = self.store.load_product_revision(
            topic_id, product_id, source_record.current_revision_id
        )
        default_title = title or _duplicate_title(
            source.title,
            source.language,
            rebuilt=self.product_is_stale(topic_id, source),
        )
        if source.family == ProductFamily.BUNDLE:
            return self.create_bundle(
                topic_id,
                title=default_title,
                member_product_ids=(item["product_id"] for item in source.member_revisions),
                collection_id=source.collection_id,
            )
        current_knowledge_ids = {
            item.knowledge_id
            for item in self.store.load_current_catalog(topic_id).items
        }
        available_selected = [
            slot.knowledge_id
            for slot in source.content_slots
            if slot.enabled and slot.knowledge_id in current_knowledge_ids
        ]
        recipe = get_recipe(source.recipe_id, source.recipe_version)
        created = self.create_product(
            topic_id,
            recipe_id=source.recipe_id,
            title=default_title,
            language=source.language,
            selected_knowledge_ids=(
                available_selected
                if len(available_selected) >= recipe.minimum_items
                else None
            ),
            collection_id=source.collection_id,
        )
        duplicate = ProductRevision.from_dict(created["revision"])
        source_by_knowledge = {
            slot.knowledge_id: slot for slot in source.content_slots
        }
        return self.update_product(
            topic_id,
            created["record"]["product_id"],
            expected_revision_id=duplicate.revision_id,
            content_slots=[
                _duplicate_slot_update(new_slot, source_by_knowledge)
                for new_slot in duplicate.content_slots
            ],
            design=source.design.to_dict(),
            output_profiles=source.output_profiles,
            listing=replace(
                source.listing,
                title=default_title[:140],
                origin=OriginType.HUMAN_EDITED,
            ).to_dict(),
            rights_confirmations=source.rights_confirmations,
        )

    def approve_product(
        self,
        topic_id: str,
        product_id: str,
        *,
        expected_revision_id: str,
    ) -> dict[str, Any]:
        record = self.store.load_product_record(topic_id, product_id)
        if record.current_revision_id != expected_revision_id:
            raise ArtifactConflictError("repurpose product changed since it was loaded")
        report = self.store.load_validation(topic_id, product_id, expected_revision_id)
        if not report or not report.get("valid"):
            raise ValidationError("a current passing validation report is required")
        revision = self.store.load_product_revision(
            topic_id, product_id, expected_revision_id
        )
        if self.product_is_stale(topic_id, revision):
            raise ValidationError("stale products cannot be approved")
        updated = replace(
            record,
            approved_revision_id=expected_revision_id,
            updated_at=_timestamp(self._clock()),
        )
        self.store.save_product_record(
            updated,
            expected_current_revision_id=expected_revision_id,
        )
        log(
            "[REPURPOSE] product approved | "
            f"Topic={topic_id} | Product={product_id} | Revision={expected_revision_id}"
        )
        return self.get_product(topic_id, product_id)

    def create_collection(
        self,
        topic_id: str,
        *,
        name: str,
        design_template_id: str,
        footer: str = "",
        output_profiles: Iterable[str] = ("A4_PDF", "US_LETTER_PDF"),
        listing_tone: str = "informative",
    ) -> CollectionPreset:
        get_design_template(design_template_id)
        now = _timestamp(self._clock())
        collection = CollectionPreset(
            collection_id=self._new_id("collection"),
            topic_id=topic_id,
            name=_required_title(name),
            design_template_id=design_template_id,
            footer=footer,
            output_profiles=_profiles(output_profiles),
            listing_tone=_required_title(listing_tone),
            created_at=now,
            updated_at=now,
        )
        self.store.save_collection(collection)
        return collection

    def product_is_stale(
        self,
        topic_id: str,
        revision: ProductRevision,
        *,
        catalog: Any | None = None,
        current_bindings: Mapping[str, str] | None = None,
    ) -> bool:
        try:
            catalog = catalog or self.store.load_current_catalog(topic_id)
            current_bindings = current_bindings or self.extractor.current_context(
                topic_id
            )["upstream_bindings"]
        except FileNotFoundError:
            return True
        by_id = {item.knowledge_id: item for item in catalog.items}
        for slot in revision.content_slots:
            if not slot.enabled:
                continue
            current = by_id.get(slot.knowledge_id)
            if current is None or current.stale or current.approval_status == "rejected":
                return True
            if current.verification_status not in {
                VerificationStatus.VERIFIED,
                VerificationStatus.OVERRIDDEN,
            }:
                return True
            snapshot = slot.provenance.get("knowledge_snapshot_sha256")
            if snapshot:
                if snapshot != canonical_sha256(current.to_dict()):
                    return True
            elif slot.provenance.get("origin_hash") != current.origin_hash:
                return True
        relevant = {
            "final_script_revision",
            "final_script_sha256",
            "fact_report_id",
            "fact_report_sha256",
            "scene_plan_sha256",
        }
        relevant.update(
            f"visual:{slot.visual_revision_id}"
            for slot in revision.content_slots
            if slot.enabled and slot.visual_revision_id
        )
        return any(
            revision.upstream_bindings.get(key) != current_bindings.get(key)
            for key in relevant
            if key in revision.upstream_bindings or key in current_bindings
        )

    def _product_payload(
        self,
        record: ProductRecord,
        revision: ProductRevision,
        *,
        include_revision: bool,
        catalog: Any | None = None,
        current_bindings: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        stale = self.product_is_stale(
            record.topic_id,
            revision,
            catalog=catalog,
            current_bindings=current_bindings,
        )
        is_current = revision.revision_id == record.current_revision_id
        is_approved = revision.revision_id == record.approved_revision_id
        validation = self.store.load_validation(
            record.topic_id, record.product_id, revision.revision_id
        )
        exports = self.store.list_exports(record.topic_id, record.product_id)
        revision_exported = any(
            item.get("revision_id") == revision.revision_id for item in exports
        )
        effective_status = (
            ProductStatus.OUTDATED.value
            if stale
            else ProductStatus.EXPORTED.value
            if is_approved and revision_exported
            else ProductStatus.APPROVED.value
            if is_approved
            else ProductStatus.READY_TO_EXPORT.value
            if validation and validation.get("valid")
            else revision.status.value
        )
        payload: dict[str, Any] = {
            "record": record.to_dict(),
            "revision_id": revision.revision_id,
            "current": is_current,
            "approved": is_approved,
            "stale": stale,
            "effective_status": effective_status,
            "validation": validation,
            "exports": exports,
        }
        if include_revision:
            payload["revision"] = revision.to_dict()
        return payload

    def _new_id(self, prefix: str) -> str:
        if self._id_factory:
            return self._id_factory(prefix)
        return new_repurpose_id(prefix)

    def _collection(
        self,
        topic_id: str,
        collection_id: str | None,
    ) -> CollectionPreset | None:
        if collection_id is None:
            return None
        for collection in self.store.list_collections(topic_id):
            if collection.collection_id == collection_id:
                return collection
        raise ValidationError(f"collection not found: {collection_id}")


def _product_bindings(
    catalog: Any,
    upstream_bindings: Mapping[str, str] | None = None,
) -> dict[str, str]:
    return {
        **dict(upstream_bindings or catalog.upstream_bindings),
        "knowledge_catalog_revision": catalog.revision_id,
        "knowledge_catalog_sha256": catalog.content_sha256,
    }


def _collection_output_profiles(
    supported: tuple[str, ...],
    collection: CollectionPreset,
) -> tuple[str, ...]:
    selected = tuple(
        profile for profile in collection.output_profiles if profile in supported
    )
    page_profiles = {"A4_PDF", "US_LETTER_PDF"}
    if page_profiles.intersection(supported) and not page_profiles.intersection(selected):
        raise ValidationError(
            "collection has no page output profile supported by this recipe"
        )
    derived = tuple(
        profile
        for profile in supported
        if profile not in page_profiles and profile not in selected
    )
    output_profiles = (*selected, *derived)
    if not output_profiles:
        raise ValidationError(
            "collection has no output profile supported by this recipe"
        )
    return output_profiles


def _duplicate_slot_update(
    new_slot: ProductContentSlot,
    source_by_knowledge: Mapping[str, ProductContentSlot],
) -> dict[str, Any]:
    source = source_by_knowledge.get(new_slot.knowledge_id)
    if source is None:
        return {
            "slot_id": new_slot.slot_id,
            "title": new_slot.title,
            "body": new_slot.body,
            "enabled": new_slot.enabled,
            "order": new_slot.order,
            "visual_revision_id": new_slot.visual_revision_id,
            "factual_override_confirmed": False,
        }
    return {
        "slot_id": new_slot.slot_id,
        "title": source.title,
        "body": source.body,
        "enabled": source.enabled,
        "order": source.order,
        "visual_revision_id": source.visual_revision_id,
        "factual_override_confirmed": bool(
            source.provenance.get("explicit_factual_override")
        ),
    }


def _updated_slots(
    current: tuple[ProductContentSlot, ...],
    values: list[Mapping[str, Any]],
) -> tuple[ProductContentSlot, ...]:
    if not isinstance(values, list):
        raise ValidationError("content_slots must be a list")
    current_by_id = {slot.slot_id: slot for slot in current}
    result: list[ProductContentSlot] = []
    for value in values:
        if not isinstance(value, Mapping):
            raise ValidationError("content slot update must be an object")
        unknown = sorted(
            set(value)
            - {
                "slot_id",
                "title",
                "body",
                "enabled",
                "order",
                "visual_revision_id",
                "factual_override_confirmed",
            }
        )
        if unknown:
            raise ValidationError(f"unknown slot update fields: {', '.join(unknown)}")
        slot_id = value.get("slot_id")
        if not isinstance(slot_id, str) or slot_id not in current_by_id:
            raise ValidationError(f"unknown product slot: {slot_id}")
        source = current_by_id[slot_id]
        result.append(
            replace(
                source,
                title=value.get("title", source.title),
                body=value.get("body", source.body),
                enabled=value.get("enabled", source.enabled),
                order=value.get("order", source.order),
                visual_revision_id=value.get(
                    "visual_revision_id", source.visual_revision_id
                ),
                origin=OriginType.HUMAN_EDITED,
                provenance={
                    **source.provenance,
                    "human_edited": True,
                    "explicit_factual_override": bool(
                        value.get("factual_override_confirmed", False)
                    ),
                },
            )
        )
    if len(result) != len(current):
        raise ValidationError("content slot updates must include every existing slot")
    return tuple(sorted(result, key=lambda item: (item.order, item.slot_id)))


def _validate_listing_edit(listing: ListingDraft) -> None:
    if len(listing.short_summary) > 240:
        raise ValidationError("listing short summary exceeds 240 characters")
    adapter = get_marketplace_adapter(listing.marketplace, listing.profile_version)
    issues = adapter.validate_listing(listing)
    if not issues:
        return
    messages = {
        "marketplace.listing.missing_field": "a required listing field is missing",
        "marketplace.listing.title_length": (
            f"listing title exceeds {adapter.profile.max_title_length} characters"
        ),
        "marketplace.listing.tag_count": (
            f"listing supports at most {adapter.profile.max_tags} tags"
        ),
        "marketplace.listing.tag_length": (
            f"a listing tag exceeds {adapter.profile.max_tag_length} characters"
        ),
    }
    details = tuple(
        dict.fromkeys(messages.get(item["code"], item["code"]) for item in issues)
    )
    raise ValidationError("invalid listing metadata: " + "; ".join(details))


def _profiles(values: Iterable[str]) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise ValidationError("output_profiles must be a list")
    result = tuple(dict.fromkeys(values))
    if not result or not all(isinstance(item, str) and item for item in result):
        raise ValidationError("output_profiles must contain non-empty strings")
    return result


def _rights(values: Mapping[str, bool]) -> dict[str, bool]:
    if not isinstance(values, Mapping) or not all(
        isinstance(key, str) and key and isinstance(value, bool)
        for key, value in values.items()
    ):
        raise ValidationError("rights_confirmations must map IDs to booleans")
    return dict(values)


def _dominant_language(slots: tuple[ProductContentSlot, ...]) -> str | None:
    languages = [
        str(slot.provenance.get("language"))
        for slot in slots
        if slot.provenance.get("language")
    ]
    return languages[0] if languages and len(set(languages)) == 1 else None


def _required_title(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("title must be a non-empty string")
    return value.strip()


def _required_language(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 32:
        raise ValidationError("language must be a non-empty short string")
    return value.strip()


def _default_product_title(
    recipe_id: str,
    fallback: str,
    language: str,
    context: Mapping[str, Any],
) -> str:
    russian = {
        "fact_card_set": "\u041a\u0430\u0440\u0442\u043e\u0447\u043a\u0438 \u0441 \u0444\u0430\u043a\u0442\u0430\u043c\u0438",
        "timeline_card_set": "\u041a\u0430\u0440\u0442\u043e\u0447\u043a\u0438 \u0445\u0440\u043e\u043d\u043e\u043b\u043e\u0433\u0438\u0438",
        "timeline_poster": "\u041f\u043b\u0430\u043a\u0430\u0442-\u0445\u0440\u043e\u043d\u043e\u043b\u043e\u0433\u0438\u044f",
        "illustrated_mini_guide": "\u0418\u043b\u043b\u044e\u0441\u0442\u0440\u0438\u0440\u043e\u0432\u0430\u043d\u043d\u044b\u0439 \u043c\u0438\u043d\u0438-\u0433\u0438\u0434",
        "quiz_answer_key": "\u0422\u0435\u0441\u0442 \u0441 \u043e\u0442\u0432\u0435\u0442\u0430\u043c\u0438",
        "quiz_worksheet_pack": "\u0422\u0435\u0441\u0442 \u0438 \u043a\u043e\u043c\u043f\u043b\u0435\u043a\u0442 \u0440\u0430\u0431\u043e\u0447\u0438\u0445 \u043b\u0438\u0441\u0442\u043e\u0432",
        "learning_pack_bundle": "\u041a\u043e\u043c\u043f\u043b\u0435\u043a\u0442 \u0443\u0447\u0435\u0431\u043d\u044b\u0445 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u043e\u0432",
        "person_card_set": "\u041a\u0430\u0440\u0442\u043e\u0447\u043a\u0438 \u043f\u0435\u0440\u0441\u043e\u043d",
        "one_page_reference": "\u041e\u0434\u043d\u043e\u0441\u0442\u0440\u0430\u043d\u0438\u0447\u043d\u0430\u044f \u043f\u0430\u043c\u044f\u0442\u043a\u0430",
        "study_guide": "\u0423\u0447\u0435\u0431\u043d\u043e\u0435 \u043f\u043e\u0441\u043e\u0431\u0438\u0435",
        "matching_activity": "\u0417\u0430\u0434\u0430\u043d\u0438\u0435 \u043d\u0430 \u0441\u043e\u043e\u0442\u0432\u0435\u0442\u0441\u0442\u0432\u0438\u0435",
    }
    label = russian.get(recipe_id, fallback) if language.startswith("ru") else fallback
    project_title = str(
        context.get("workspace", {}).get("topic_metadata", {}).get("title") or ""
    ).strip()
    value = f"{project_title} - {label}" if project_title else label
    return value[:160].rstrip(" -")


def _duplicate_title(title: str, language: str, *, rebuilt: bool) -> str:
    russian = language.casefold().startswith("ru")
    if russian:
        suffix = " - \u043e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u043e" if rebuilt else " - \u043a\u043e\u043f\u0438\u044f"
    else:
        suffix = " - Rebuilt" if rebuilt else " - Copy"
    return f"{title}{suffix}"[:160].rstrip(" -")


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
