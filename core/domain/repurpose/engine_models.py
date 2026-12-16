"""Describe knowledge relations, rights, layouts and product engine records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Mapping

from core.domain.repurpose.models import KnowledgeType, canonical_sha256
from exceptions.validation import ValidationError


DIGITAL_PRODUCT_ENGINE_SCHEMA_VERSION = 2


class KnowledgeRelationType(str, Enum):
    RELATED_TO = "related_to"
    CAUSES = "causes"
    CAUSED_BY = "caused_by"
    COMPARES_WITH = "compares_with"
    PART_OF = "part_of"
    LOCATED_IN = "located_in"
    OCCURS_DURING = "occurs_during"
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    ANSWERS = "answers"
    DEPICTS = "depicts"


class RightsStatus(str, Enum):
    UNKNOWN = "unknown"
    CLEARED = "cleared"
    RESTRICTED = "restricted"
    PUBLIC_DOMAIN = "public_domain"
    LICENSED = "licensed"


class AudienceProfile(str, Enum):
    GENERAL = "general"
    HISTORY_ENTHUSIAST = "history_enthusiast"
    STUDENT = "student"
    TEACHER = "teacher"
    YOUNGER_AUDIENCE = "younger_audience"


class QualityMode(str, Enum):
    DRAFT = "draft"
    PRODUCTION = "production"
    PREMIUM = "premium"


class OpportunityStatus(str, Enum):
    EXCELLENT = "excellent"
    STRONG = "strong"
    GOOD = "good"
    WEAK = "weak"
    BLOCKED = "blocked"


class LayoutFamily(str, Enum):
    CARD_GRID = "card_grid"
    SINGLE_CARD = "single_card"
    TIMELINE = "timeline"
    POSTER = "poster"
    GUIDE_PAGE = "guide_page"
    WORKSHEET = "worksheet"
    COVER = "cover"
    COMPARISON = "comparison"
    MAP = "map"


@dataclass(frozen=True)
class KnowledgeRelation:
    relation_id: str
    source_knowledge_id: str
    target_knowledge_id: str
    relation_type: KnowledgeRelationType
    source_refs: tuple[str, ...] = ()
    note: str = ""

    def __post_init__(self) -> None:
        _safe_id(self.relation_id, "relation_id")
        _safe_id(self.source_knowledge_id, "source_knowledge_id")
        _safe_id(self.target_knowledge_id, "target_knowledge_id")
        if self.source_knowledge_id == self.target_knowledge_id:
            raise ValidationError("knowledge relation cannot target itself")
        object.__setattr__(self, "relation_type", KnowledgeRelationType(self.relation_type))
        _string_tuple(self.source_refs, "relation source_refs", allow_empty=True)
        if not isinstance(self.note, str):
            raise ValidationError("relation note must be a string")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "relation_type": self.relation_type.value,
            "source_refs": list(self.source_refs),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "KnowledgeRelation":
        data = _strict(value, cls, "knowledge relation")
        data["source_refs"] = _tuple(data.get("source_refs", []), "relation source_refs")
        return cls(**data)


@dataclass(frozen=True)
class UsageRights:
    status: RightsStatus = RightsStatus.UNKNOWN
    license_name: str = ""
    source_url: str = ""
    commercial_use: bool = False
    derivatives_allowed: bool = False
    attribution: str = ""
    reviewed_at: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", RightsStatus(self.status))
        for value, name in (
            (self.license_name, "license_name"),
            (self.source_url, "source_url"),
            (self.attribution, "attribution"),
        ):
            if not isinstance(value, str):
                raise ValidationError(f"{name} must be a string")
        if not isinstance(self.commercial_use, bool) or not isinstance(
            self.derivatives_allowed, bool
        ):
            raise ValidationError("rights permissions must be booleans")
        if self.reviewed_at is not None and not isinstance(self.reviewed_at, str):
            raise ValidationError("rights reviewed_at must be a string or null")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "status": self.status.value}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "UsageRights":
        return cls(**_strict(value, cls, "usage rights"))


@dataclass(frozen=True)
class KnowledgeNodeState:
    knowledge_id: str
    knowledge_type: KnowledgeType
    revision_number: int
    is_current: bool
    content_sha256: str
    rights: UsageRights = field(default_factory=UsageRights)
    product_usage_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _safe_id(self.knowledge_id, "knowledge_id")
        object.__setattr__(self, "knowledge_type", KnowledgeType(self.knowledge_type))
        _positive_int(self.revision_number, "revision_number")
        if not isinstance(self.is_current, bool):
            raise ValidationError("is_current must be a boolean")
        _sha256(self.content_sha256, "content_sha256")
        if not isinstance(self.rights, UsageRights):
            raise ValidationError("rights must be UsageRights")
        _string_tuple(self.product_usage_ids, "product_usage_ids", allow_empty=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "knowledge_type": self.knowledge_type.value,
            "rights": self.rights.to_dict(),
            "product_usage_ids": list(self.product_usage_ids),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "KnowledgeNodeState":
        data = _strict(value, cls, "knowledge node state")
        data["rights"] = UsageRights.from_dict(_mapping(data.get("rights"), "rights"))
        data["product_usage_ids"] = _tuple(
            data.get("product_usage_ids", []), "product_usage_ids"
        )
        return cls(**data)


@dataclass(frozen=True)
class ProductOverride:
    knowledge_id: str
    field: str
    value: str
    reason: str = ""

    def __post_init__(self) -> None:
        _safe_id(self.knowledge_id, "override knowledge_id")
        if self.field not in {"title", "body", "answer", "caption", "date_label"}:
            raise ValidationError("unsupported product override field")
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValidationError("product override value must not be empty")
        if not isinstance(self.reason, str):
            raise ValidationError("product override reason must be a string")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductOverride":
        return cls(**_strict(value, cls, "product override"))


@dataclass(frozen=True)
class ProductVariant:
    variant_id: str
    product_id: str
    base_revision_id: str
    language: str
    page_size: str
    content_count: int
    audience: AudienceProfile
    theme_id: str
    density: str
    marketplace_profile: str
    overrides: tuple[ProductOverride, ...] = ()
    options: dict[str, Any] = field(default_factory=dict)
    effective_design_sha256: str = ""

    def __post_init__(self) -> None:
        for value, name in (
            (self.variant_id, "variant_id"),
            (self.product_id, "product_id"),
            (self.base_revision_id, "base_revision_id"),
            (self.theme_id, "theme_id"),
        ):
            _safe_id(value, name)
        if self.language not in {"en", "ru"}:
            raise ValidationError("variant language must be en or ru")
        if self.page_size not in {"A4", "US_LETTER"}:
            raise ValidationError("variant page_size must be A4 or US_LETTER")
        _positive_int(self.content_count, "content_count")
        object.__setattr__(self, "audience", AudienceProfile(self.audience))
        if self.density not in {"airy", "comfortable", "compact"}:
            raise ValidationError("variant density is invalid")
        _safe_id(self.marketplace_profile, "marketplace_profile")
        if not isinstance(self.overrides, tuple) or not all(
            isinstance(item, ProductOverride) for item in self.overrides
        ):
            raise ValidationError("variant overrides must be ProductOverride values")
        if not isinstance(self.options, dict):
            raise ValidationError("variant options must be an object")
        expected = canonical_sha256(self._design_payload())
        if self.effective_design_sha256 and self.effective_design_sha256 != expected:
            raise ValidationError("variant effective design hash mismatch")
        object.__setattr__(self, "effective_design_sha256", expected)

    def _design_payload(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "page_size": self.page_size,
            "content_count": self.content_count,
            "audience": self.audience.value,
            "theme_id": self.theme_id,
            "density": self.density,
            "marketplace_profile": self.marketplace_profile,
            "options": dict(self.options),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "product_id": self.product_id,
            "base_revision_id": self.base_revision_id,
            **self._design_payload(),
            "overrides": [item.to_dict() for item in self.overrides],
            "effective_design_sha256": self.effective_design_sha256,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductVariant":
        data = _strict(value, cls, "product variant")
        raw = data.get("overrides", [])
        if not isinstance(raw, list):
            raise ValidationError("variant overrides must be a list")
        data["overrides"] = tuple(ProductOverride.from_dict(item) for item in raw)
        data["options"] = _mapping(data.get("options", {}), "variant options")
        return cls(**data)


@dataclass(frozen=True)
class ProductDependency:
    dependency_id: str
    consumer_product_id: str
    dependency_type: str
    source_id: str
    source_revision_id: str
    source_sha256: str

    def __post_init__(self) -> None:
        for value, name in (
            (self.dependency_id, "dependency_id"),
            (self.consumer_product_id, "consumer_product_id"),
            (self.source_id, "source_id"),
            (self.source_revision_id, "source_revision_id"),
        ):
            _safe_id(value, name)
        if self.dependency_type not in {
            "knowledge",
            "product_revision",
            "design_snapshot",
            "visual_revision",
            "marketplace_profile",
        }:
            raise ValidationError("unsupported product dependency type")
        _sha256(self.source_sha256, "dependency source_sha256")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductDependency":
        return cls(**_strict(value, cls, "product dependency"))


@dataclass(frozen=True)
class ProductLine:
    line_id: str
    topic_id: str
    name: str
    product_ids: tuple[str, ...]
    theme_id: str
    audience: AudienceProfile
    effective_design_snapshot: dict[str, Any]
    created_at: str

    def __post_init__(self) -> None:
        _safe_id(self.line_id, "line_id")
        _safe_id(self.topic_id, "topic_id")
        _safe_id(self.theme_id, "theme_id")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError("product line name must not be empty")
        _string_tuple(self.product_ids, "product_ids", allow_empty=True)
        object.__setattr__(self, "audience", AudienceProfile(self.audience))
        if not isinstance(self.effective_design_snapshot, dict):
            raise ValidationError("effective_design_snapshot must be an object")
        if not isinstance(self.created_at, str) or not self.created_at:
            raise ValidationError("product line created_at must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "product_ids": list(self.product_ids),
            "audience": self.audience.value,
            "effective_design_snapshot": dict(self.effective_design_snapshot),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductLine":
        data = _strict(value, cls, "product line")
        data["product_ids"] = _tuple(data.get("product_ids", []), "product_ids")
        data["effective_design_snapshot"] = _mapping(
            data.get("effective_design_snapshot"), "effective_design_snapshot"
        )
        return cls(**data)


@dataclass(frozen=True)
class CompositionBlock:
    block_id: str
    kind: str
    source_ids: tuple[str, ...]
    text: str
    visual_revision_id: str | None
    options: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _safe_id(self.block_id, "block_id")
        _safe_id(self.kind, "composition block kind")
        _string_tuple(self.source_ids, "composition source_ids", allow_empty=True)
        if not isinstance(self.text, str):
            raise ValidationError("composition block text must be a string")
        if self.visual_revision_id is not None:
            _safe_id(self.visual_revision_id, "visual_revision_id")
        if not isinstance(self.options, dict):
            raise ValidationError("composition block options must be an object")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "source_ids": list(self.source_ids),
            "options": dict(self.options),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "CompositionBlock":
        data = _strict(value, cls, "composition block")
        data["source_ids"] = _tuple(data.get("source_ids", []), "composition source_ids")
        data["options"] = _mapping(data.get("options", {}), "composition options")
        return cls(**data)


@dataclass(frozen=True)
class CompositionPage:
    page_id: str
    layout_family: LayoutFamily
    blocks: tuple[CompositionBlock, ...]
    width_px: int
    height_px: int
    page_number: int
    options: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _safe_id(self.page_id, "page_id")
        object.__setattr__(self, "layout_family", LayoutFamily(self.layout_family))
        if not isinstance(self.blocks, tuple) or not all(
            isinstance(item, CompositionBlock) for item in self.blocks
        ):
            raise ValidationError("composition blocks must be CompositionBlock values")
        _positive_int(self.width_px, "width_px")
        _positive_int(self.height_px, "height_px")
        _positive_int(self.page_number, "page_number")
        if not isinstance(self.options, dict):
            raise ValidationError("composition page options must be an object")

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_id": self.page_id,
            "layout_family": self.layout_family.value,
            "blocks": [item.to_dict() for item in self.blocks],
            "width_px": self.width_px,
            "height_px": self.height_px,
            "page_number": self.page_number,
            "options": dict(self.options),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "CompositionPage":
        data = _strict(value, cls, "composition page")
        raw = data.get("blocks")
        if not isinstance(raw, list):
            raise ValidationError("composition blocks must be a list")
        data["blocks"] = tuple(CompositionBlock.from_dict(item) for item in raw)
        data["options"] = _mapping(data.get("options", {}), "composition page options")
        return cls(**data)


@dataclass(frozen=True)
class CompositionDocument:
    composition_id: str
    product_id: str
    revision_id: str
    variant_id: str
    theme_id: str
    pages: tuple[CompositionPage, ...]
    decisions: tuple[dict[str, Any], ...]
    composition_sha256: str = ""

    def __post_init__(self) -> None:
        for value, name in (
            (self.composition_id, "composition_id"),
            (self.product_id, "product_id"),
            (self.revision_id, "revision_id"),
            (self.variant_id, "variant_id"),
            (self.theme_id, "theme_id"),
        ):
            _safe_id(value, name)
        if not self.pages or not all(isinstance(item, CompositionPage) for item in self.pages):
            raise ValidationError("composition must contain typed pages")
        if not isinstance(self.decisions, tuple) or not all(
            isinstance(item, dict) for item in self.decisions
        ):
            raise ValidationError("composition decisions must be objects")
        expected = canonical_sha256(self._hash_payload())
        if self.composition_sha256 and self.composition_sha256 != expected:
            raise ValidationError("composition hash mismatch")
        object.__setattr__(self, "composition_sha256", expected)

    def _hash_payload(self) -> dict[str, Any]:
        return {
            "composition_id": self.composition_id,
            "product_id": self.product_id,
            "revision_id": self.revision_id,
            "variant_id": self.variant_id,
            "theme_id": self.theme_id,
            "pages": [item.to_dict() for item in self.pages],
            "decisions": [dict(item) for item in self.decisions],
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self._hash_payload(), "composition_sha256": self.composition_sha256}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "CompositionDocument":
        data = _strict(value, cls, "composition document")
        raw_pages = data.get("pages")
        if not isinstance(raw_pages, list):
            raise ValidationError("composition pages must be a list")
        data["pages"] = tuple(CompositionPage.from_dict(item) for item in raw_pages)
        raw_decisions = data.get("decisions")
        if not isinstance(raw_decisions, list) or not all(
            isinstance(item, dict) for item in raw_decisions
        ):
            raise ValidationError("composition decisions must be a list of objects")
        data["decisions"] = tuple(dict(item) for item in raw_decisions)
        return cls(**data)


@dataclass(frozen=True)
class HealthArea:
    area: str
    score: int
    status: str
    reason_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.area not in {
            "content",
            "factual",
            "visual",
            "layout",
            "print",
            "rights",
            "buyer",
            "listing",
            "marketplace",
        }:
            raise ValidationError("unsupported product health area")
        if isinstance(self.score, bool) or not isinstance(self.score, int) or not 0 <= self.score <= 100:
            raise ValidationError("health area score must be between 0 and 100")
        if self.status not in {"pass", "warning", "blocked"}:
            raise ValidationError("health area status is invalid")
        _string_tuple(self.reason_codes, "health reason_codes", allow_empty=True)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "reason_codes": list(self.reason_codes)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "HealthArea":
        data = _strict(value, cls, "health area")
        data["reason_codes"] = _tuple(data.get("reason_codes", []), "health reason_codes")
        return cls(**data)


@dataclass(frozen=True)
class ProductHealth:
    product_id: str
    revision_id: str
    mode: QualityMode
    areas: tuple[HealthArea, ...]
    score: int
    status: str
    blocker_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _safe_id(self.product_id, "health product_id")
        _safe_id(self.revision_id, "health revision_id")
        object.__setattr__(self, "mode", QualityMode(self.mode))
        if not isinstance(self.areas, tuple) or not self.areas or not all(
            isinstance(item, HealthArea) for item in self.areas
        ):
            raise ValidationError("product health must contain typed areas")
        if len({item.area for item in self.areas}) != len(self.areas):
            raise ValidationError("product health areas must be unique")
        if isinstance(self.score, bool) or not isinstance(self.score, int) or not 0 <= self.score <= 100:
            raise ValidationError("product health score must be between 0 and 100")
        if self.status not in {"ready", "warning", "blocked"}:
            raise ValidationError("product health status is invalid")
        _string_tuple(self.blocker_codes, "product health blocker_codes", allow_empty=True)
        if self.blocker_codes and self.status != "blocked":
            raise ValidationError("product health blockers must override status")

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "revision_id": self.revision_id,
            "mode": self.mode.value,
            "areas": [item.to_dict() for item in self.areas],
            "score": self.score,
            "status": self.status,
            "blocker_codes": list(self.blocker_codes),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProductHealth":
        data = _strict(value, cls, "product health")
        raw = data.get("areas")
        if not isinstance(raw, list):
            raise ValidationError("product health areas must be a list")
        data["areas"] = tuple(HealthArea.from_dict(item) for item in raw)
        data["blocker_codes"] = _tuple(
            data.get("blocker_codes", []), "product health blocker_codes"
        )
        return cls(**data)


@dataclass(frozen=True)
class DigitalProductEngineState:
    topic_id: str
    updated_at: str
    knowledge_catalog_revision_id: str | None = None
    knowledge_nodes: tuple[KnowledgeNodeState, ...] = ()
    relations: tuple[KnowledgeRelation, ...] = ()
    variants: tuple[ProductVariant, ...] = ()
    product_lines: tuple[ProductLine, ...] = ()
    dependencies: tuple[ProductDependency, ...] = ()
    schema_version: int = DIGITAL_PRODUCT_ENGINE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != DIGITAL_PRODUCT_ENGINE_SCHEMA_VERSION:
            raise ValidationError("unsupported digital product engine schema version")
        _safe_id(self.topic_id, "engine topic_id")
        if self.knowledge_catalog_revision_id is not None:
            _safe_id(self.knowledge_catalog_revision_id, "knowledge_catalog_revision_id")
        if not isinstance(self.updated_at, str) or not self.updated_at:
            raise ValidationError("engine updated_at must not be empty")
        _typed_unique(self.knowledge_nodes, KnowledgeNodeState, "knowledge nodes", "knowledge_id")
        _typed_unique(self.relations, KnowledgeRelation, "knowledge relations", "relation_id")
        _typed_unique(self.variants, ProductVariant, "product variants", "variant_id")
        _typed_unique(self.product_lines, ProductLine, "product lines", "line_id")
        _typed_unique(self.dependencies, ProductDependency, "dependencies", "dependency_id")
        knowledge_ids = {item.knowledge_id for item in self.knowledge_nodes}
        for relation in self.relations:
            if relation.source_knowledge_id not in knowledge_ids or relation.target_knowledge_id not in knowledge_ids:
                raise ValidationError("knowledge relation references an unknown node")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "updated_at": self.updated_at,
            "knowledge_catalog_revision_id": self.knowledge_catalog_revision_id,
            "knowledge_nodes": [item.to_dict() for item in self.knowledge_nodes],
            "relations": [item.to_dict() for item in self.relations],
            "variants": [item.to_dict() for item in self.variants],
            "product_lines": [item.to_dict() for item in self.product_lines],
            "dependencies": [item.to_dict() for item in self.dependencies],
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "DigitalProductEngineState":
        data = _strict(value, cls, "digital product engine state")
        converters = {
            "knowledge_nodes": KnowledgeNodeState.from_dict,
            "relations": KnowledgeRelation.from_dict,
            "variants": ProductVariant.from_dict,
            "product_lines": ProductLine.from_dict,
            "dependencies": ProductDependency.from_dict,
        }
        for name, converter in converters.items():
            raw = data.get(name, [])
            if not isinstance(raw, list):
                raise ValidationError(f"engine {name} must be a list")
            data[name] = tuple(converter(item) for item in raw)
        return cls(**data)


def _strict(value: Mapping[str, Any], model: type, label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{label} must be an object")
    unknown = sorted(set(value) - set(model.__dataclass_fields__))
    if unknown:
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")
    return dict(value)


def _safe_id(value: Any, name: str) -> None:
    from core.domain.repurpose.models import _safe_id as validate_safe_id

    validate_safe_id(value, name)


def _sha256(value: Any, name: str) -> None:
    if not isinstance(value, str) or len(value) != 64 or any(
        char not in "0123456789abcdef" for char in value
    ):
        raise ValidationError(f"{name} must be a lowercase SHA-256")


def _positive_int(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValidationError(f"{name} must be a positive integer")


def _string_tuple(value: Any, name: str, *, allow_empty: bool) -> None:
    if not isinstance(value, tuple) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValidationError(f"{name} must be a tuple of non-empty strings")
    if not allow_empty and not value:
        raise ValidationError(f"{name} must not be empty")


def _tuple(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise ValidationError(f"{name} must be a list of non-empty strings")
    return tuple(value)


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError(f"{name} must be an object")
    return dict(value)


def _typed_unique(values: Any, expected: type, label: str, id_field: str) -> None:
    if not isinstance(values, tuple) or not all(isinstance(item, expected) for item in values):
        raise ValidationError(f"{label} must contain {expected.__name__} values")
    identifiers = [getattr(item, id_field) for item in values]
    if len(identifiers) != len(set(identifiers)):
        raise ValidationError(f"{label} identifiers must be unique")
