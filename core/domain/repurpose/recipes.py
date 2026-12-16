"""Catalog the available product recipes and design templates."""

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
    flagship: bool = False
    product_family_id: str = "reference_printable"
    default_layout: str = "reference_grid"
    supported_variants: tuple[str, ...] = (
        "language",
        "page_size",
        "audience",
        "theme",
        "density",
        "marketplace",
    )
    audience_profiles: tuple[str, ...] = (
        "general",
        "history_enthusiast",
        "student",
        "teacher",
        "younger_audience",
    )
    auto_compose_policy: str = "balanced"
    buyer_artifacts: tuple[str, ...] = (
        "customer_download",
        "printing_instructions",
        "digital_notice",
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "family": self.family.value,
            "knowledge_types": [item.value for item in self.knowledge_types],
            "content_slots": list(self.content_slots),
            "supported_layouts": list(self.supported_layouts),
            "supported_formats": list(self.supported_formats),
            "validation_rules": list(self.validation_rules),
            "supported_variants": list(self.supported_variants),
            "audience_profiles": list(self.audience_profiles),
            "buyer_artifacts": list(self.buyer_artifacts),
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
    max_files: int = 100
    max_file_size_bytes: int = 2_147_483_647
    listing_image_count: int = 10

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "required_listing_fields": list(self.required_listing_fields),
            "supported_customer_formats": list(self.supported_customer_formats),
            "warnings": list(self.warnings),
            "max_files": self.max_files,
            "max_file_size_bytes": self.max_file_size_bytes,
            "listing_image_count": self.listing_image_count,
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


_LEGACY_RECIPES = {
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


_V2_RECIPES = {
    recipe.recipe_id: recipe
    for recipe in (
        ProductRecipe(
            "fact_card_set",
            2,
            ProductFamily.CARD,
            "Fact Card Set",
            "A numbered, provenance-aware printable card system with sheet and individual-card outputs.",
            (
                KnowledgeType.FACT,
                KnowledgeType.PERSON,
                KnowledgeType.PLACE,
                KnowledgeType.CONCEPT,
                KnowledgeType.STATISTIC,
                KnowledgeType.DEFINITION,
                KnowledgeType.CLAIM,
            ),
            4,
            12,
            True,
            ("front", "optional_back", "caption", "evidence", "optional_image"),
            ("front_only", "front_back", "individual_cards"),
            ("A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"),
            "museum_archive",
            _COMMON_RULES + ("card_count", "unique_cards", "cut_margins", "card_numbering"),
            flagship=True,
            product_family_id="knowledge_cards",
            default_layout="card_grid",
            supported_variants=(
                "language",
                "page_size",
                "content_count",
                "audience",
                "theme",
                "density",
                "card_mode",
                "ordering",
                "marketplace",
            ),
            auto_compose_policy="cards_12_balanced",
            buyer_artifacts=(
                "a4_card_sheets",
                "letter_card_sheets",
                "individual_cards",
                "printing_instructions",
                "digital_notice",
            ),
        ),
        ProductRecipe(
            "timeline_poster",
            2,
            ProductFamily.POSTER,
            "Timeline Poster",
            "A chronological Event/Period poster that reports missing dates instead of omitting entries.",
            (KnowledgeType.EVENT, KnowledgeType.PERIOD),
            8,
            12,
            True,
            ("title", "events", "periods", "captions", "sources", "optional_images"),
            ("vertical_timeline", "horizontal_timeline", "museum_timeline"),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "vintage_editorial",
            _COMMON_RULES + ("chronology", "date_quality", "timeline_count", "no_silent_omission"),
            flagship=True,
            product_family_id="timeline",
            default_layout="vertical_timeline",
            supported_variants=(
                "language",
                "page_size",
                "content_count",
                "audience",
                "theme",
                "density",
                "timeline_layout",
                "marketplace",
            ),
            auto_compose_policy="timeline_12_chronological",
            buyer_artifacts=("poster_pdf", "print_preview", "printing_instructions", "digital_notice"),
        ),
        ProductRecipe(
            "illustrated_mini_guide",
            2,
            ProductFamily.DOCUMENT,
            "Illustrated Mini Guide",
            "An editorial guide with cover, context, people, chronology, causes, takeaways, glossary, and sources.",
            (
                KnowledgeType.FACT,
                KnowledgeType.EVENT,
                KnowledgeType.PERSON,
                KnowledgeType.CONCEPT,
                KnowledgeType.CAUSE_EFFECT,
                KnowledgeType.DEFINITION,
                KnowledgeType.PERIOD,
                KnowledgeType.CLAIM,
                KnowledgeType.VISUAL_CANDIDATE,
            ),
            8,
            16,
            True,
            (
                "cover",
                "introduction",
                "context",
                "people",
                "timeline",
                "events",
                "cause_effect",
                "visuals",
                "takeaways",
                "glossary",
                "sources",
            ),
            ("editorial_guide",),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "modern_reference",
            _COMMON_RULES
            + ("editorial_sections", "source_section", "page_flow", "orphans", "duplicate_sections"),
            flagship=True,
            product_family_id="illustrated_guide",
            default_layout="guide_page",
            auto_compose_policy="guide_editorial_sections",
            buyer_artifacts=("guide_pdf", "print_preview", "printing_instructions", "digital_notice"),
        ),
        ProductRecipe(
            "quiz_worksheet_pack",
            2,
            ProductFamily.ACTIVITY,
            "Quiz + Worksheet Pack",
            "A quiz, exact answer key, and at least one audience-aware worksheet derived from approved knowledge.",
            (
                KnowledgeType.QUESTION,
                KnowledgeType.FACT,
                KnowledgeType.PERSON,
                KnowledgeType.CONCEPT,
                KnowledgeType.LEARNING_OBJECTIVE,
            ),
            6,
            12,
            True,
            ("learning_objectives", "quiz", "answer_key", "worksheet"),
            ("quiz_with_answer_key", "matching", "fill_in_blank", "short_answer"),
            ("A4_PDF", "US_LETTER_PDF", "PREVIEW_PNG"),
            "illustrated_learning",
            _COMMON_RULES + ("answer_key", "answer_dependencies", "worksheet_required", "audience_fit"),
            flagship=True,
            product_family_id="learning_activity",
            default_layout="worksheet",
            auto_compose_policy="quiz_plus_matching",
            buyer_artifacts=(
                "quiz_pdf",
                "answer_key",
                "worksheet",
                "printing_instructions",
                "digital_notice",
            ),
        ),
        ProductRecipe(
            "learning_pack_bundle",
            2,
            ProductFamily.BUNDLE,
            "Learning Bundle",
            "An immutable themed bundle bound to exact approved product revisions and customer exports.",
            (),
            2,
            4,
            False,
            ("cover", "member_products", "contents", "buyer_guide"),
            ("bundle",),
            ("ZIP",),
            "academic_clean",
            (
                "current_members",
                "approved_members",
                "member_exports",
                "exact_member_revisions",
                "coherent_theme",
                "coherent_series",
            ),
            flagship=True,
            product_family_id="learning_bundle",
            default_layout="cover",
            supported_variants=("language", "audience", "theme", "marketplace"),
            auto_compose_policy="bundle_exact_revisions",
            buyer_artifacts=("bundle_zip", "contents_guide", "digital_notice"),
        ),
    )
}


RECIPE_VERSIONS = {
    (recipe.recipe_id, recipe.recipe_version): recipe
    for recipe in (*_LEGACY_RECIPES.values(), *_V2_RECIPES.values())
}

# Public registry always exposes the latest recipe while exact historical versions
# remain addressable through get_recipe(recipe_id, version).
RECIPES = {**_LEGACY_RECIPES, **_V2_RECIPES}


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
        _template(
            "documentary",
            "Documentary",
            background="#111827",
            surface="#1f2937",
            text="#f9fafb",
            muted_text="#d1d5db",
            accent="#e6b566",
            border="#4b5563",
            image_frame="documentary",
        ),
        _template(
            "vintage_editorial",
            "Vintage Editorial",
            background="#f4ead2",
            accent="#a53b2d",
            border="#6e4b32",
            image_frame="vintage",
            title_scale=1.08,
        ),
        _template(
            "modern_reference",
            "Modern Reference",
            background="#f7f9fc",
            accent="#315efb",
            border="#d0d5dd",
            spacing_scale=1.05,
        ),
        _template(
            "academic_clean",
            "Academic Clean",
            background="#ffffff",
            accent="#264653",
            border="#cbd5e1",
            image_frame="captioned",
        ),
        _template(
            "illustrated_learning",
            "Illustrated Learning",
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
    max_files=5,
    max_file_size_bytes=20 * 1024 * 1024,
    listing_image_count=10,
)


GENERIC_MARKETPLACE_PROFILE = MarketplaceProfile(
    marketplace="generic",
    profile_version="generic-local-v1",
    label="Generic local marketplace profile",
    max_title_length=160,
    max_tags=20,
    max_tag_length=32,
    required_listing_fields=(
        "title",
        "description",
        "contents",
        "file_formats",
        "printing_instructions",
        "usage_notes",
        "ai_disclosure",
    ),
    supported_customer_formats=("PDF", "PNG", "JPG", "ZIP", "TXT"),
    warnings=(
        "This generic profile is an offline packaging contract.",
        "Review the destination marketplace policy before publishing.",
    ),
    max_files=100,
    max_file_size_bytes=2_147_483_647,
    listing_image_count=10,
)


MARKETPLACE_PROFILES = {
    item.marketplace: item
    for item in (ETSY_MARKETPLACE_PROFILE, GENERIC_MARKETPLACE_PROFILE)
}


def get_recipe(recipe_id: str, version: int | None = None) -> ProductRecipe:
    if version is None:
        try:
            return RECIPES[recipe_id]
        except KeyError as exc:
            raise ValidationError(f"repurpose recipe not found: {recipe_id}") from exc
    try:
        return RECIPE_VERSIONS[(recipe_id, version)]
    except KeyError as exc:
        if recipe_id not in RECIPES:
            raise ValidationError(f"repurpose recipe not found: {recipe_id}") from exc
        raise ValidationError(f"unsupported recipe version: {recipe_id}.v{version}") from exc


def get_design_template(template_id: str) -> DesignTemplate:
    try:
        return DESIGN_TEMPLATES[template_id]
    except KeyError as exc:
        raise ValidationError(f"design template not found: {template_id}") from exc


def get_marketplace_profile(
    marketplace: str,
    profile_version: str | None = None,
) -> MarketplaceProfile:
    try:
        profile = MARKETPLACE_PROFILES[marketplace]
    except KeyError as exc:
        raise ValidationError(f"marketplace profile not found: {marketplace}") from exc
    if profile_version and profile_version != profile.profile_version:
        raise ValidationError(f"marketplace profile version not found: {profile_version}")
    return profile
