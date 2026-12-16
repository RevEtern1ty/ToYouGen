"""Represent verified knowledge and products derived from it."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Mapping

from exceptions.validation import ValidationError


REPURPOSE_SCHEMA_VERSION = 1
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class KnowledgeType(str, Enum):
    FACT = "fact"
    EVENT = "event"
    PERSON = "person"
    PLACE = "place"
    CONCEPT = "concept"
    QUESTION = "question"
    CAUSE_EFFECT = "cause_effect"
    COMPARISON = "comparison"
    STATISTIC = "statistic"
    DEFINITION = "definition"
    RELATIONSHIP = "relationship"
    PERIOD = "period"
    CLAIM = "claim"
    VISUAL_CANDIDATE = "visual_candidate"
    LEARNING_OBJECTIVE = "learning_objective"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    NEEDS_REVIEW = "needs_review"
    OVERRIDDEN = "overridden"
    REJECTED = "rejected"


class OriginType(str, Enum):
    DETERMINISTIC = "deterministic"
    PROVIDER_ASSISTED = "provider_assisted"
    AI_GENERATED = "ai_generated"
    HUMAN_EDITED = "human_edited"
    MANUAL_IMPORT = "manual_import"


class ProductFamily(str, Enum):
    CARD = "card"
    POSTER = "poster"
    DOCUMENT = "document"
    ACTIVITY = "activity"
    BUNDLE = "bundle"


class ProductStatus(str, Enum):
    DRAFT = "draft"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    OUTDATED = "outdated"
    READY_TO_EXPORT = "ready_to_export"
    EXPORTED = "exported"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class KnowledgeItem:
    knowledge_id: str
    type: KnowledgeType
    title: str
    body: str
    short_body: str
    language: str
    origin: OriginType
    source_refs: tuple[str, ...]
    claim_refs: tuple[str, ...]
    scene_refs: tuple[str, ...]
    script_revision: str | None
    visual_refs: tuple[str, ...]
    verification_status: VerificationStatus
    evidence_strength: str | None
    approval_status: str
    created_at: str
    updated_at: str
    origin_hash: str
    stale: bool = False
    answer: str | None = None
    date_label: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _safe_id(self.knowledge_id, "knowledge_id")
        object.__setattr__(self, "type", KnowledgeType(self.type))
        object.__setattr__(self, "origin", OriginType(self.origin))
        object.__setattr__(
            self,
            "verification_status",
            VerificationStatus(self.verification_status),
        )
        for value, name in (
            (self.title, "title"),
            (self.body, "body"),
            (self.short_body, "short_body"),
            (self.language, "language"),
            (self.approval_status, "approval_status"),
        ):
            _required_text(value, name)
        _timestamp(self.created_at, "created_at")
        _timestamp(self.updated_at, "updated_at")
        _sha256(self.origin_hash, "origin_hash")
        _string_tuple(self.source_refs, "source_refs")
        _string_tuple(self.claim_refs, "claim_refs")
        _string_tuple(self.scene_refs, "scene_refs")
        _string_tuple(self.visual_refs, "visual_refs")
        _optional_text(self.script_revision, "script_revision")
        _optional_text(self.evidence_strength, "evidence_strength")
        _optional_text(self.answer, "answer")
        _optional_text(self.date_label, "date_label")
        if not isinstance(self.stale, bool):
            raise ValidationError("knowledge stale must be a boolean")
        if not isinstance(self.metadata, dict):
            raise ValidationError("knowledge metadata must be an object")

    def to_dict(self) -> dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id,
            "type": self.type.value,
            "title": self.title,
            "body": self.body,
            "short_body": self.short_body,
            "language": self.language,
            "origin": self.origin.value,
            "source_refs": list(self.source_refs),
            "claim_refs": list(self.claim_refs),
            "scene_refs": list(self.scene_refs),
            "script_revision": self.script_revision,
            "visual_refs": list(self.visual_refs),
            "verification_status": self.verification_status.value,
            "evidence_strength": self.evidence_strength,
            "approval_status": self.approval_status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "origin_hash": self.origin_hash,
            "stale": self.stale,
            "answer": self.answer,
            "date_label": self.date_label,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "KnowledgeItem":
        data = _strict_values(value, cls, "knowledge item")
        for name in ("source_refs", "claim_refs", "scene_refs", "visual_refs"):
            data[name] = _tuple_from_list(data.get(name), name)
        data["metadata"] = _mapping(data.get("metadata"), "metadata")
        return cls(**data)


@dataclass(frozen=True)
class KnowledgeCatalogRevision:
    revision_id: str
    topic_id: str
    created_at: str
    extractor_version: str
    upstream_bindings: dict[str, str]
    items: tuple[KnowledgeItem, ...]
    content_sha256: str
    parent_revision_id: str | None = None
    schema_version: int = REPURPOSE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _schema(self.schema_version)
        _safe_id(self.revision_id, "revision_id")
        _safe_id(self.topic_id, "topic_id")
        _optional_safe_id(self.parent_revision_id, "parent_revision_id")
        _timestamp(self.created_at, "created_at")
        _required_text(self.extractor_version, "extractor_version")
        _bindings(self.upstream_bindings)
        if not isinstance(self.items, tuple):
            raise ValidationError("knowledge items must be a tuple")
        identifiers = [item.knowledge_id for item in self.items]
        if len(identifiers) != len(set(identifiers)):
            raise ValidationError("knowledge IDs must be unique")
        _sha256(self.content_sha256, "content_sha256")
        if self.content_sha256 != canonical_sha256(
            [item.to_dict() for item in self.items]
        ):
            raise ValidationError("knowledge catalog content hash mismatch")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision_id": self.revision_id,
            "topic_id": self.topic_id,
            "parent_revision_id": self.parent_revision_id,
            "created_at": self.created_at,
            "extractor_version": self.extractor_version,
            "upstream_bindings": dict(self.upstream_bindings),
            "items": [item.to_dict() for item in self.items],
            "content_sha256": self.content_sha256,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "KnowledgeCatalogRevision":
        data = _strict_values(value, cls, "knowledge catalog revision")
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            raise ValidationError("knowledge items must be a list")
        data["items"] = tuple(KnowledgeItem.from_dict(item) for item in raw_items)
        data["upstream_bindings"] = _string_mapping(
            data.get("upstream_bindings"), "upstream_bindings"
        )
        return cls(**data)


@dataclass(frozen=True)
class ProductContentSlot:
    slot_id: str
    knowledge_id: str
    title: str
    body: str
    original_body: str
    enabled: bool
    order: int
    visual_revision_id: str | None
    origin: OriginType
    provenance: dict[str, Any]
    answer: str | None = None

    def __post_init__(self) -> None:
        _safe_id(self.slot_id, "slot_id")
        _safe_id(self.knowledge_id, "knowledge_id")
        _required_text(self.title, "slot title")
        _required_text(self.body, "slot body")
        _required_text(self.original_body, "slot original_body")
        if not isinstance(self.enabled, bool):
            raise ValidationError("slot enabled must be a boolean")
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 0:
            raise ValidationError("slot order must be a non-negative integer")
        _optional_safe_id(self.visual_revision_id, "visual_revision_id")
        object.__setattr__(self, "origin", OriginType(self.origin))
        if not isinstance(self.provenance, dict):
            raise ValidationError("slot provenance must be an object")
        _optional_text(self.answer, "answer")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "origin": self.origin.value, "provenance": dict(self.provenance)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductContentSlot":
        data = _strict_values(value, cls, "product content slot")
        data["provenance"] = _mapping(data.get("provenance"), "provenance")
        return cls(**data)


@dataclass(frozen=True)
class DesignConfiguration:
    template_id: str = "minimal_modern"
    page_size: str = "A4"
    orientation: str = "portrait"
    image_emphasis: str = "balanced"
    text_density: str = "comfortable"
    accent_theme: str = "default"
    footer: str = ""
    safe_margin_in: float = 0.25
    bleed_in: float = 0.0
    crop_marks: bool = False
    card_columns: int = 2
    card_width_in: float = 3.5
    card_height_in: float = 5.0
    image_crop: str = "cover"
    typography_scale: float = 1.0

    def __post_init__(self) -> None:
        _safe_id(self.template_id, "template_id")
        if self.page_size not in {"A4", "US_LETTER"}:
            raise ValidationError("page_size must be A4 or US_LETTER")
        if self.orientation not in {"portrait", "landscape"}:
            raise ValidationError("orientation is invalid")
        if self.image_emphasis not in {"none", "balanced", "image_forward"}:
            raise ValidationError("image_emphasis is invalid")
        if self.text_density not in {"airy", "comfortable", "compact"}:
            raise ValidationError("text_density is invalid")
        _safe_id(self.accent_theme, "accent_theme")
        if not isinstance(self.footer, str) or len(self.footer) > 120:
            raise ValidationError("footer must be at most 120 characters")
        _bounded_number(self.safe_margin_in, "safe_margin_in", 0.125, 1.0)
        _bounded_number(self.bleed_in, "bleed_in", 0.0, 0.25)
        if not isinstance(self.crop_marks, bool):
            raise ValidationError("crop_marks must be a boolean")
        if (
            isinstance(self.card_columns, bool)
            or not isinstance(self.card_columns, int)
            or not 1 <= self.card_columns <= 4
        ):
            raise ValidationError("card_columns must be between 1 and 4")
        _bounded_number(self.card_width_in, "card_width_in", 2.0, 8.0)
        _bounded_number(self.card_height_in, "card_height_in", 2.0, 10.0)
        if self.image_crop not in {"cover", "contain", "none"}:
            raise ValidationError("image_crop is invalid")
        _bounded_number(self.typography_scale, "typography_scale", 0.75, 1.35)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "DesignConfiguration":
        return cls(**_strict_values(value, cls, "design configuration"))


@dataclass(frozen=True)
class ListingDraft:
    title: str
    short_summary: str
    description: str
    tags: tuple[str, ...]
    keywords: tuple[str, ...]
    contents: tuple[str, ...]
    file_formats: tuple[str, ...]
    printing_instructions: str
    usage_notes: str
    ai_disclosure: str
    marketplace: str = "etsy"
    profile_version: str = "etsy-local-v1"
    origin: OriginType = OriginType.DETERMINISTIC

    def __post_init__(self) -> None:
        for value, name in (
            (self.title, "listing title"),
            (self.short_summary, "listing short_summary"),
            (self.description, "listing description"),
            (self.printing_instructions, "printing_instructions"),
            (self.usage_notes, "usage_notes"),
            (self.ai_disclosure, "ai_disclosure"),
            (self.marketplace, "marketplace"),
            (self.profile_version, "profile_version"),
        ):
            _required_text(value, name)
        for value, name in (
            (self.tags, "tags"),
            (self.keywords, "keywords"),
            (self.contents, "contents"),
            (self.file_formats, "file_formats"),
        ):
            _string_tuple(value, name)
        object.__setattr__(self, "origin", OriginType(self.origin))

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "tags": list(self.tags),
            "keywords": list(self.keywords),
            "contents": list(self.contents),
            "file_formats": list(self.file_formats),
            "origin": self.origin.value,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ListingDraft":
        data = _strict_values(value, cls, "listing draft")
        for name in ("tags", "keywords", "contents", "file_formats"):
            data[name] = _tuple_from_list(data.get(name), name)
        return cls(**data)


@dataclass(frozen=True)
class ProductRevision:
    revision_id: str
    product_id: str
    topic_id: str
    recipe_id: str
    recipe_version: int
    family: ProductFamily
    title: str
    language: str
    status: ProductStatus
    parent_revision_id: str | None
    created_at: str
    knowledge_catalog_revision_id: str
    upstream_bindings: dict[str, str]
    content_slots: tuple[ProductContentSlot, ...]
    design: DesignConfiguration
    output_profiles: tuple[str, ...]
    listing: ListingDraft
    rights_confirmations: dict[str, bool]
    validation: dict[str, Any]
    origin_metadata: dict[str, Any]
    collection_id: str | None = None
    member_revisions: tuple[dict[str, str], ...] = ()
    revision_sha256: str = ""
    schema_version: int = REPURPOSE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _schema(self.schema_version)
        for value, name in (
            (self.revision_id, "revision_id"),
            (self.product_id, "product_id"),
            (self.topic_id, "topic_id"),
            (self.recipe_id, "recipe_id"),
            (self.knowledge_catalog_revision_id, "knowledge_catalog_revision_id"),
        ):
            _safe_id(value, name)
        _optional_safe_id(self.parent_revision_id, "parent_revision_id")
        _optional_safe_id(self.collection_id, "collection_id")
        if (
            isinstance(self.recipe_version, bool)
            or not isinstance(self.recipe_version, int)
            or self.recipe_version < 1
        ):
            raise ValidationError("recipe_version must be a positive integer")
        object.__setattr__(self, "family", ProductFamily(self.family))
        object.__setattr__(self, "status", ProductStatus(self.status))
        _required_text(self.title, "product title")
        _required_text(self.language, "product language")
        _timestamp(self.created_at, "created_at")
        _bindings(self.upstream_bindings)
        if not isinstance(self.content_slots, tuple):
            raise ValidationError("content_slots must be a tuple")
        slot_ids = [slot.slot_id for slot in self.content_slots]
        if len(slot_ids) != len(set(slot_ids)):
            raise ValidationError("product slot IDs must be unique")
        if not isinstance(self.design, DesignConfiguration):
            raise ValidationError("design must be a DesignConfiguration")
        _string_tuple(self.output_profiles, "output_profiles")
        if not isinstance(self.listing, ListingDraft):
            raise ValidationError("listing must be a ListingDraft")
        if not isinstance(self.rights_confirmations, dict) or not all(
            isinstance(key, str) and isinstance(value, bool)
            for key, value in self.rights_confirmations.items()
        ):
            raise ValidationError("rights_confirmations must map IDs to booleans")
        for value, name in (
            (self.validation, "validation"),
            (self.origin_metadata, "origin_metadata"),
        ):
            if not isinstance(value, dict):
                raise ValidationError(f"{name} must be an object")
        if not isinstance(self.member_revisions, tuple) or not all(
            isinstance(item, dict)
            and set(item) == {"product_id", "revision_id"}
            and all(isinstance(part, str) and _SAFE_ID_RE.fullmatch(part) for part in item.values())
            for item in self.member_revisions
        ):
            raise ValidationError("member_revisions must contain safe product/revision IDs")
        expected = canonical_sha256(self._hash_payload())
        if self.revision_sha256 and self.revision_sha256 != expected:
            raise ValidationError("product revision hash mismatch")
        object.__setattr__(self, "revision_sha256", expected)

    def _hash_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision_id": self.revision_id,
            "product_id": self.product_id,
            "topic_id": self.topic_id,
            "recipe_id": self.recipe_id,
            "recipe_version": self.recipe_version,
            "family": self.family.value,
            "title": self.title,
            "language": self.language,
            "status": self.status.value,
            "parent_revision_id": self.parent_revision_id,
            "created_at": self.created_at,
            "knowledge_catalog_revision_id": self.knowledge_catalog_revision_id,
            "upstream_bindings": dict(self.upstream_bindings),
            "content_slots": [slot.to_dict() for slot in self.content_slots],
            "design": self.design.to_dict(),
            "output_profiles": list(self.output_profiles),
            "listing": self.listing.to_dict(),
            "rights_confirmations": dict(self.rights_confirmations),
            "validation": dict(self.validation),
            "origin_metadata": dict(self.origin_metadata),
            "collection_id": self.collection_id,
            "member_revisions": [dict(item) for item in self.member_revisions],
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self._hash_payload(), "revision_sha256": self.revision_sha256}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductRevision":
        data = _strict_values(value, cls, "product revision")
        raw_slots = data.get("content_slots")
        if not isinstance(raw_slots, list):
            raise ValidationError("content_slots must be a list")
        data["content_slots"] = tuple(ProductContentSlot.from_dict(item) for item in raw_slots)
        data["design"] = DesignConfiguration.from_dict(
            _mapping(data.get("design"), "design")
        )
        data["listing"] = ListingDraft.from_dict(
            _mapping(data.get("listing"), "listing")
        )
        data["output_profiles"] = _tuple_from_list(
            data.get("output_profiles"), "output_profiles"
        )
        raw_members = data.get("member_revisions", [])
        if not isinstance(raw_members, list):
            raise ValidationError("member_revisions must be a list")
        data["member_revisions"] = tuple(dict(item) for item in raw_members)
        data["upstream_bindings"] = _string_mapping(
            data.get("upstream_bindings"), "upstream_bindings"
        )
        data["rights_confirmations"] = _bool_mapping(
            data.get("rights_confirmations"), "rights_confirmations"
        )
        data["validation"] = _mapping(data.get("validation"), "validation")
        data["origin_metadata"] = _mapping(
            data.get("origin_metadata"), "origin_metadata"
        )
        return cls(**data)


@dataclass(frozen=True)
class ProductRecord:
    product_id: str
    topic_id: str
    recipe_id: str
    recipe_version: int
    family: ProductFamily
    title: str
    current_revision_id: str
    approved_revision_id: str | None
    revision_ids: tuple[str, ...]
    export_ids: tuple[str, ...]
    created_at: str
    updated_at: str
    collection_id: str | None = None
    schema_version: int = REPURPOSE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _schema(self.schema_version)
        for value, name in (
            (self.product_id, "product_id"),
            (self.topic_id, "topic_id"),
            (self.recipe_id, "recipe_id"),
            (self.current_revision_id, "current_revision_id"),
        ):
            _safe_id(value, name)
        _optional_safe_id(self.approved_revision_id, "approved_revision_id")
        _optional_safe_id(self.collection_id, "collection_id")
        object.__setattr__(self, "family", ProductFamily(self.family))
        _required_text(self.title, "product title")
        _string_tuple(self.revision_ids, "revision_ids")
        _string_tuple(self.export_ids, "export_ids")
        if self.current_revision_id not in self.revision_ids:
            raise ValidationError("current revision must belong to product history")
        if self.approved_revision_id and self.approved_revision_id not in self.revision_ids:
            raise ValidationError("approved revision must belong to product history")
        _timestamp(self.created_at, "created_at")
        _timestamp(self.updated_at, "updated_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "family": self.family.value,
            "revision_ids": list(self.revision_ids),
            "export_ids": list(self.export_ids),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductRecord":
        data = _strict_values(value, cls, "product record")
        data["revision_ids"] = _tuple_from_list(data.get("revision_ids"), "revision_ids")
        data["export_ids"] = _tuple_from_list(data.get("export_ids"), "export_ids")
        return cls(**data)


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    severity: str
    message: str
    target: str | None = None
    remediation: str | None = None

    def __post_init__(self) -> None:
        _safe_id(self.code, "validation code")
        if self.severity not in {"blocker", "warning"}:
            raise ValidationError("validation severity is invalid")
        _required_text(self.message, "validation message")
        _optional_text(self.target, "validation target")
        _optional_text(self.remediation, "validation remediation")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RepurposeValidationReport:
    report_id: str
    topic_id: str
    product_id: str
    revision_id: str
    created_at: str
    validator_version: str
    issues: tuple[ValidationIssue, ...]
    checks: tuple[dict[str, Any], ...]
    schema_version: int = REPURPOSE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _schema(self.schema_version)
        for value, name in (
            (self.report_id, "report_id"),
            (self.topic_id, "topic_id"),
            (self.product_id, "product_id"),
            (self.revision_id, "revision_id"),
        ):
            _safe_id(value, name)
        _timestamp(self.created_at, "created_at")
        _required_text(self.validator_version, "validator_version")
        if not isinstance(self.issues, tuple):
            raise ValidationError("validation issues must be a tuple")
        if not isinstance(self.checks, tuple) or not all(
            isinstance(item, dict) for item in self.checks
        ):
            raise ValidationError("validation checks must be a tuple of objects")

    @property
    def valid(self) -> bool:
        return not any(issue.severity == "blocker" for issue in self.issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "report_id": self.report_id,
            "topic_id": self.topic_id,
            "product_id": self.product_id,
            "revision_id": self.revision_id,
            "created_at": self.created_at,
            "validator_version": self.validator_version,
            "valid": self.valid,
            "blocker_count": sum(issue.severity == "blocker" for issue in self.issues),
            "warning_count": sum(issue.severity == "warning" for issue in self.issues),
            "issues": [issue.to_dict() for issue in self.issues],
            "checks": [dict(item) for item in self.checks],
        }


@dataclass(frozen=True)
class CollectionPreset:
    collection_id: str
    topic_id: str
    name: str
    design_template_id: str
    footer: str
    output_profiles: tuple[str, ...]
    listing_tone: str
    created_at: str
    updated_at: str
    schema_version: int = REPURPOSE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _schema(self.schema_version)
        _safe_id(self.collection_id, "collection_id")
        _safe_id(self.topic_id, "topic_id")
        _safe_id(self.design_template_id, "design_template_id")
        _required_text(self.name, "collection name")
        if not isinstance(self.footer, str) or len(self.footer) > 120:
            raise ValidationError("collection footer is too long")
        _string_tuple(self.output_profiles, "output_profiles")
        _required_text(self.listing_tone, "listing_tone")
        _timestamp(self.created_at, "created_at")
        _timestamp(self.updated_at, "updated_at")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "output_profiles": list(self.output_profiles)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "CollectionPreset":
        data = _strict_values(value, cls, "collection preset")
        data["output_profiles"] = _tuple_from_list(
            data.get("output_profiles"), "output_profiles"
        )
        return cls(**data)


def canonical_sha256(value: Any) -> str:
    try:
        payload = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"repurpose value must be JSON serializable: {exc}") from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _strict_values(value: Mapping[str, Any], model: type, label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{label} must be an object")
    allowed = set(model.__dataclass_fields__)
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")
    return dict(value)


def _schema(value: Any) -> None:
    if value != REPURPOSE_SCHEMA_VERSION:
        raise ValidationError("unsupported repurpose schema version")


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value


def _optional_text(value: Any, name: str) -> None:
    if value is not None and (not isinstance(value, str) or not value.strip()):
        raise ValidationError(f"{name} must be a non-empty string or null")


def _safe_id(value: Any, name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) > 128
        or not _SAFE_ID_RE.fullmatch(value)
    ):
        raise ValidationError(f"{name} must be storage-safe")
    return value


def _optional_safe_id(value: Any, name: str) -> None:
    if value is not None:
        _safe_id(value, name)


def _sha256(value: Any, name: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValidationError(f"{name} must be a lowercase SHA-256")


def _timestamp(value: Any, name: str) -> None:
    _required_text(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{name} must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValidationError(f"{name} must include a timezone")


def _string_tuple(value: Any, name: str) -> None:
    if not isinstance(value, tuple) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValidationError(f"{name} must be a tuple of non-empty strings")


def _tuple_from_list(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValidationError(f"{name} must be a list of strings")
    return tuple(value)


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError(f"{name} must be an object")
    return dict(value)


def _string_mapping(value: Any, name: str) -> dict[str, str]:
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(item, str) for key, item in value.items()
    ):
        raise ValidationError(f"{name} must map strings to strings")
    return dict(value)


def _bool_mapping(value: Any, name: str) -> dict[str, bool]:
    if not isinstance(value, dict) or not all(
        isinstance(key, str) and isinstance(item, bool) for key, item in value.items()
    ):
        raise ValidationError(f"{name} must map strings to booleans")
    return dict(value)


def _bindings(value: Any) -> None:
    bindings = _string_mapping(value, "upstream_bindings")
    for key, item in bindings.items():
        _required_text(key, "upstream binding key")
        _required_text(item, "upstream binding value")


def _bounded_number(value: Any, name: str, minimum: float, maximum: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number")
    if not minimum <= float(value) <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}")
