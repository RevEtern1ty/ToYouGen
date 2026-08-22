from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from core.domain.repurpose.models import KnowledgeType, ProductFamily
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ProductRecipe:
    recipe_id: str
    recipe_version: int
    family: ProductFamily
    display_name: str
    description: str
    knowledge_types: tuple[KnowledgeType, ...]
    minimum_items: int
    recommended_items: int
    requires_approved_script: bool
    content_slots: tuple[str, ...]
    supported_layouts: tuple[str, ...]
    supported_formats: tuple[str, ...]
    default_design_template: str
    validation_rules: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "family": self.family.value,
            "knowledge_types": [item.value for item in self.knowledge_types],
            "content_slots": list(self.content_slots),
            "supported_layouts": list(self.supported_layouts),
            "supported_formats": list(self.supported_formats),
            "validation_rules": list(self.validation_rules),
        }


@dataclass(frozen=True)
class DesignTemplate:
    template_id: str
    version: int
    display_name: str
    tokens: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MarketplaceProfile:
    marketplace: str
    profile_version: str
    label: str
    max_title_length: int
    max_tags: int
    max_tag_length: int
    required_listing_fields: tuple[str, ...]
    supported_customer_formats: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "required_listing_fields": list(self.required_listing_fields),
            "supported_customer_formats": list(self.supported_customer_formats),
            "warnings": list(self.warnings),
            "live_marketplace_state_verified": False,
        }


_COMMON_RULES = (
    "current_upstream",
    "verified_factual_slots",
    "rights_compatible",
    "listing_complete",
    "render_integrity",
    "text_fit",
)


RECIPES = {
    recipe.recipe_id: recipe
    for recipe in (
        ProductRecipe(
            "fact_card_set",
            1,
            ProductFamily.CARD,
            "Fact Card Set",
            "Printable cards derived from verified project facts.",
            (KnowledgeType.FACT,),
            4,
            12,
            True,
            ("front", "optional_back", "optional_image"),
            ("front_only", "front_back"),
            ("A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"),
            "museum_archive",
            _COMMON_RULES + ("card_count",),
        ),
        ProductRecipe(
            "timeline_card_set",
            1,
            ProductFamily.CARD,
            "Timeline Card Set",
            "Chronological printable cards derived from reviewed dated events.",
            (KnowledgeType.EVENT,),
            4,
            8,
            True,
            ("date", "front", "optional_image"),
            ("front_only", "front_back"),
            ("A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"),
            "vintage_history",
            _COMMON_RULES + ("chronology", "card_count"),
        ),
        ProductRecipe(
            "timeline_poster",
            1,
            ProductFamily.POSTER,
            "Timeline Poster",
            "A deterministic one-page timeline poster.",
            (KnowledgeType.EVENT,),
            4,
            8,
            True,
            ("title", "events", "optional_images"),
            ("vertical_timeline", "horizontal_timeline"),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "vintage_history",
            _COMMON_RULES + ("chronology", "one_page"),
        ),
        ProductRecipe(
            "illustrated_mini_guide",
            1,
            ProductFamily.DOCUMENT,
            "Illustrated Mini Guide",
            "A short sectioned guide built from approved project knowledge.",
            (KnowledgeType.FACT, KnowledgeType.EVENT, KnowledgeType.CONCEPT),
            4,
            8,
            True,
            ("cover", "sections", "callouts", "further_reading"),
            ("sectioned_guide",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "minimal_modern",
            _COMMON_RULES + ("section_count", "source_section"),
        ),
        ProductRecipe(
            "quiz_answer_key",
            1,
            ProductFamily.ACTIVITY,
            "Quiz and Answer Key",
            "A printable quiz whose explicit answers remain bound to verified facts.",
            (KnowledgeType.QUESTION,),
            4,
            10,
            True,
            ("questions", "answers"),
            ("quiz_with_answer_key",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "kids_educational",
            _COMMON_RULES + ("answer_key",),
        ),
        ProductRecipe(
            "person_card_set",
            1,
            ProductFamily.CARD,
            "Person Card Set",
            "Reviewed people presented as printable reference cards.",
            (KnowledgeType.PERSON,),
            4,
            8,
            True,
            ("front", "optional_back", "optional_image"),
            ("front_only", "front_back"),
            ("A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"),
            "museum_archive",
            _COMMON_RULES + ("card_count",),
        ),
        ProductRecipe(
            "one_page_reference",
            1,
            ProductFamily.POSTER,
            "One-page Reference Sheet",
            "A compact reference sheet built from verified facts and concepts.",
            (KnowledgeType.FACT, KnowledgeType.CONCEPT),
            4,
            8,
            True,
            ("title", "reference_blocks"),
            ("reference_grid",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "minimal_modern",
            _COMMON_RULES + ("one_page",),
        ),
        ProductRecipe(
            "study_guide",
            1,
            ProductFamily.DOCUMENT,
            "Study Guide",
            "A structured printable study guide with facts and review questions.",
            (KnowledgeType.FACT, KnowledgeType.QUESTION),
            6,
            12,
            True,
            ("sections", "review_questions", "further_reading"),
            ("study_guide",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "minimal_modern",
            _COMMON_RULES + ("source_section",),
        ),
        ProductRecipe(
            "matching_activity",
            1,
            ProductFamily.ACTIVITY,
            "Matching Activity",
            "A matching worksheet and answer key derived from reviewed knowledge.",
            (KnowledgeType.FACT, KnowledgeType.PERSON, KnowledgeType.CONCEPT),
            6,
            10,
            True,
            ("prompts", "matches", "answers"),
            ("matching_with_answer_key",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "kids_educational",
            _COMMON_RULES + ("answer_key",),
        ),
        ProductRecipe(
            "learning_pack_bundle",
            1,
            ProductFamily.BUNDLE,
            "Learning Pack Bundle",
            "A customer package composed from approved product revisions.",
            (),
            2,
            3,
            False,
            ("member_products", "contents"),
            ("bundle",),
            ("ZIP",),
            "minimal_modern",
            ("current_members", "approved_members", "member_exports"),
        ),
    )
}


_BASE_TEMPLATE_TOKENS = {
    "surface": "#ffffff",
    "text": "#172033",
    "muted_text": "#667085",
    "font_family": "Unicode Sans",
    "title_scale": 1.0,
    "body_scale": 1.0,
    "spacing_scale": 1.0,
    "border_width": 2,
    "image_frame": "clean",
    "footer": True,
    "page_margin_in": 0.35,
}


def _template(template_id: str, name: str, **tokens: Any) -> DesignTemplate:
    return DesignTemplate(template_id, 1, name, {**_BASE_TEMPLATE_TOKENS, **tokens})


DESIGN_TEMPLATES = {
    item.template_id: item
    for item in (
        _template(
            "museum_archive",
            "Museum Archive",
            background="#ede5d5",
            accent="#8b5e34",
            border="#4e3b2c",
            image_frame="archival",
        ),
        _template(
            "vintage_history",
            "Vintage History",
            background="#f4ead2",
            accent="#a53b2d",
            border="#6e4b32",
            image_frame="vintage",
        ),
        _template(
            "minimal_modern",
            "Minimal Modern",
            background="#f7f9fc",
            accent="#315efb",
            border="#d0d5dd",
        ),
        _template(
            "dark_documentary",
            "Dark Documentary",
            background="#111827",
            surface="#1f2937",
            text="#f9fafb",
            muted_text="#d1d5db",
            accent="#e6b566",
            border="#4b5563",
        ),
        _template(
            "kids_educational",
            "Kids Educational",
            background="#fff8e7",
            accent="#e75b5b",
            border="#2a9d8f",
            title_scale=1.1,
            spacing_scale=1.1,
            image_frame="rounded",
        ),
    )
}


ETSY_MARKETPLACE_PROFILE = MarketplaceProfile(
    marketplace="etsy",
    profile_version="etsy-local-v1",
    label="Etsy local profile",
    max_title_length=140,
    max_tags=13,
    max_tag_length=20,
    required_listing_fields=(
        "title",
        "description",
        "tags",
        "contents",
        "file_formats",
        "printing_instructions",
        "usage_notes",
        "ai_disclosure",
    ),
    supported_customer_formats=("PDF", "PNG", "JPG", "ZIP", "TXT"),
    warnings=(
        "This is a versioned offline profile, not verified live marketplace state.",
        "Review marketplace policy before publishing.",
    ),
)


def get_recipe(recipe_id: str, version: int | None = None) -> ProductRecipe:
    try:
        recipe = RECIPES[recipe_id]
    except KeyError as exc:
        raise ValidationError(f"repurpose recipe not found: {recipe_id}") from exc
    if version is not None and version != recipe.recipe_version:
        raise ValidationError(
            f"unsupported recipe version: {recipe_id}.v{version}"
        )
    return recipe


def get_design_template(template_id: str) -> DesignTemplate:
    try:
        return DESIGN_TEMPLATES[template_id]
    except KeyError as exc:
        raise ValidationError(f"design template not found: {template_id}") from exc


def get_marketplace_profile(
    marketplace: str,
    profile_version: str | None = None,
) -> MarketplaceProfile:
    if marketplace != ETSY_MARKETPLACE_PROFILE.marketplace:
        raise ValidationError(f"marketplace profile not found: {marketplace}")
    if profile_version and profile_version != ETSY_MARKETPLACE_PROFILE.profile_version:
        raise ValidationError(f"marketplace profile version not found: {profile_version}")
    return ETSY_MARKETPLACE_PROFILE
