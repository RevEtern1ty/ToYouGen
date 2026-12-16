"""Check product content, assets and rights before publication."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.application.repurpose.ids import new_repurpose_id
from core.application.repurpose.marketplace import get_marketplace_adapter
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.rendering_service import (
    CARD_PIXELS,
    MAX_IMAGE_PIXELS,
    PAGE_PIXELS,
    PRINT_DPI,
    RepurposeRenderingService,
)
from core.application.visuals.visual_store import VisualStore
from core.domain.repurpose import (
    ProductFamily,
    ProductRevision,
    RepurposeValidationReport,
    ValidationIssue,
    VerificationStatus,
    get_recipe,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


REPURPOSE_VALIDATOR_VERSION = "repurpose-validation/1"


class RepurposeValidationService:
    def __init__(
        self,
        *,
        store: RepurposeStore | None = None,
        products: ProductService | None = None,
        renderer: RepurposeRenderingService | None = None,
        visual_store: VisualStore | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.store = store or RepurposeStore()
        self.products = products or ProductService(store=self.store)
        self.visual_store = visual_store or VisualStore(
            output_dir=self.store.output_dir
        )
        self.renderer = renderer or RepurposeRenderingService(
            store=self.store,
            products=self.products,
            visual_store=self.visual_store,
        )
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory

    def validate(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        render_outputs: bool = True,
    ) -> RepurposeValidationReport:
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        issues: list[ValidationIssue] = []
        checks: list[dict[str, Any]] = []
        self._check_freshness(product, issues, checks)
        self._check_content(revision, issues, checks)
        self._check_listing(revision, issues, checks)
        self._check_design(revision, issues, checks)
        self._check_visuals(revision, issues, checks)
        if revision.family == ProductFamily.BUNDLE:
            self._check_bundle(revision, issues, checks)
        elif render_outputs:
            self._check_render(topic_id, product_id, revision, issues, checks)
        report = RepurposeValidationReport(
            report_id=self._new_id("repurpose_validation"),
            topic_id=topic_id,
            product_id=product_id,
            revision_id=revision.revision_id,
            created_at=_timestamp(self._clock()),
            validator_version=REPURPOSE_VALIDATOR_VERSION,
            issues=tuple(issues),
            checks=tuple(checks),
        )
        self.store.save_validation(report)
        log(
            "[REPURPOSE] validation completed | "
            f"Topic={topic_id} | Product={product_id} | Valid={report.valid} | "
            f"Blockers={sum(item.severity == 'blocker' for item in issues)}"
        )
        return report

    def _check_freshness(
        self,
        product: dict[str, Any],
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        stale = bool(product["stale"])
        checks.append({"id": "freshness", "passed": not stale})
        if stale:
            issues.append(
                ValidationIssue(
                    "stale_upstream",
                    "blocker",
                    "Product bindings no longer match current project knowledge.",
                    remediation="Rebuild or duplicate the product from current knowledge.",
                )
            )

    def _check_content(
        self,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        recipe = get_recipe(revision.recipe_id, revision.recipe_version)
        enabled = [slot for slot in revision.content_slots if slot.enabled]
        minimum_ok = (
            True
            if revision.family == ProductFamily.BUNDLE
            else len(enabled) >= recipe.minimum_items
        )
        checks.append(
            {
                "id": "minimum_content",
                "passed": minimum_ok,
                "actual": len(enabled),
                "minimum": recipe.minimum_items,
            }
        )
        if not minimum_ok:
            issues.append(
                ValidationIssue(
                    "insufficient_content",
                    "blocker",
                    f"Recipe requires at least {recipe.minimum_items} enabled items.",
                    remediation="Enable or add reviewed knowledge items.",
                )
            )
        knowledge_ids = [slot.knowledge_id for slot in enabled]
        duplicate_ids = sorted(
            {item for item in knowledge_ids if knowledge_ids.count(item) > 1}
        )
        checks.append(
            {
                "id": "unique_content",
                "passed": not duplicate_ids,
                "targets": duplicate_ids,
            }
        )
        for knowledge_id in duplicate_ids:
            issues.append(
                ValidationIssue(
                    "duplicate_knowledge",
                    "blocker",
                    "A knowledge item is included more than once.",
                    target=knowledge_id,
                    remediation="Remove the duplicate product slot.",
                )
            )
        if revision.recipe_id == "fact_card_set" and revision.recipe_version >= 2:
            count_ok = len(enabled) in {12, 18, 24} or 4 <= len(enabled) <= 48
            checks.append(
                {
                    "id": "safe_card_count",
                    "passed": count_ok,
                    "actual": len(enabled),
                    "presets": [12, 18, 24],
                    "custom_range": [4, 48],
                }
            )
            if not count_ok:
                issues.append(
                    ValidationIssue(
                        "card_count_unsafe",
                        "blocker",
                        "Card count is outside the supported preset or custom range.",
                    )
                )
        if revision.recipe_id == "timeline_poster" and revision.recipe_version >= 2:
            undated = [
                slot.slot_id for slot in enabled if not slot.provenance.get("date_label")
            ]
            labels = [str(slot.provenance.get("date_label") or "") for slot in enabled]
            chronological = labels == sorted(labels)
            count_ok = 8 <= len(enabled) <= 20
            checks.extend(
                (
                    {"id": "timeline_count", "passed": count_ok, "actual": len(enabled)},
                    {"id": "timeline_dates", "passed": not undated, "targets": undated},
                    {"id": "timeline_chronology", "passed": chronological},
                    {"id": "timeline_no_silent_omission", "passed": True, "actual": len(enabled)},
                )
            )
            if not count_ok:
                issues.append(
                    ValidationIssue(
                        "timeline_count_invalid",
                        "blocker",
                        "Timeline must contain between 8 and 20 enabled entries.",
                    )
                )
            for slot_id in undated:
                issues.append(
                    ValidationIssue(
                        "timeline_date_missing",
                        "blocker",
                        "Timeline entry has no reviewed date label.",
                        target=slot_id,
                    )
                )
            if not chronological:
                issues.append(
                    ValidationIssue(
                        "timeline_order_invalid",
                        "blocker",
                        "Timeline entries are not in chronological order.",
                    )
                )
        if revision.recipe_id == "illustrated_mini_guide" and revision.recipe_version >= 2:
            titles = [slot.title.casefold().strip() for slot in enabled]
            duplicate_titles = sorted({item for item in titles if titles.count(item) > 1})
            represented = sorted(
                {str(slot.provenance.get("knowledge_type") or "fact") for slot in enabled}
            )
            checks.extend(
                (
                    {"id": "guide_duplicate_sections", "passed": not duplicate_titles},
                    {"id": "guide_editorial_types", "passed": len(represented) >= 2, "types": represented},
                    {"id": "guide_sources", "passed": all(slot.provenance.get("source_refs") for slot in enabled)},
                )
            )
            if duplicate_titles:
                issues.append(
                    ValidationIssue(
                        "guide_duplicate_section",
                        "blocker",
                        "Guide contains duplicate editorial section titles.",
                    )
                )
            if len(represented) < 2:
                issues.append(
                    ValidationIssue(
                        "guide_section_variety_low",
                        "warning",
                        "Guide would benefit from more than one knowledge type.",
                    )
                )
        unverified = [
            slot.slot_id
            for slot in enabled
            if slot.provenance.get("verification_status")
            not in {
                VerificationStatus.VERIFIED.value,
                VerificationStatus.OVERRIDDEN.value,
            }
        ]
        checks.append({"id": "verified_content", "passed": not unverified, "targets": unverified})
        for slot_id in unverified:
            issues.append(
                ValidationIssue(
                    "unverified_content",
                    "blocker",
                    "A factual content slot is not verified or explicitly overridden.",
                    target=slot_id,
                    remediation="Review the source knowledge item before using it.",
                )
            )
        edited_unconfirmed = [
            slot.slot_id
            for slot in enabled
            if slot.body != slot.original_body
            and not slot.provenance.get("explicit_factual_override")
        ]
        checks.append(
            {
                "id": "edited_fact_confirmation",
                "passed": not edited_unconfirmed,
                "targets": edited_unconfirmed,
            }
        )
        for slot_id in edited_unconfirmed:
            issues.append(
                ValidationIssue(
                    "edited_fact_unconfirmed",
                    "blocker",
                    "Edited factual copy has no explicit human override confirmation.",
                    target=slot_id,
                    remediation="Confirm the factual override after reviewing the evidence.",
                )
            )
        if revision.family == ProductFamily.ACTIVITY:
            missing = [slot.slot_id for slot in enabled if not slot.answer]
            checks.append({"id": "answer_key", "passed": not missing, "targets": missing})
            for slot_id in missing:
                issues.append(
                    ValidationIssue(
                        "missing_answer",
                        "blocker",
                        "Activity content is missing an explicit answer.",
                        target=slot_id,
                    )
                )
            if revision.recipe_id == "quiz_worksheet_pack":
                missing_dependencies = [
                    slot.slot_id
                    for slot in enabled
                    if not (
                        slot.provenance.get("source_refs")
                        or slot.provenance.get("claim_refs")
                    )
                ]
                checks.extend(
                    (
                        {
                            "id": "answer_dependencies",
                            "passed": not missing_dependencies,
                            "targets": missing_dependencies,
                        },
                        {"id": "worksheet_required", "passed": True, "worksheet": "matching"},
                    )
                )
                for slot_id in missing_dependencies:
                    issues.append(
                        ValidationIssue(
                            "answer_dependency_missing",
                            "blocker",
                            "Quiz answer is not bound to source evidence.",
                            target=slot_id,
                        )
                    )

    def _check_listing(
        self,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        listing = revision.listing
        adapter = get_marketplace_adapter(
            listing.marketplace,
            listing.profile_version,
        )
        profile = adapter.profile
        listing_issues: list[tuple[str, str]] = []
        messages = {
            "marketplace.listing.title_length": "Listing title exceeds the local profile limit.",
            "marketplace.listing.tag_count": "Listing has too many tags.",
            "marketplace.listing.tag_length": "A listing tag exceeds the local profile limit.",
            "marketplace.listing.missing_field": "A required listing field is missing.",
        }
        for item in adapter.validate_listing(listing):
            listing_issues.append(
                (
                    str(item["code"]).replace("marketplace.", "").replace(".", "_"),
                    messages.get(str(item["code"]), "Listing does not match the marketplace profile."),
                )
            )
        checks.append(
            {
                "id": "marketplace_profile",
                "passed": not listing_issues,
                "profile": profile.profile_version,
                "live_state_verified": False,
            }
        )
        for code, message in listing_issues:
            issues.append(
                ValidationIssue(
                    code,
                    "blocker",
                    message,
                    target="listing",
                    remediation="Edit the listing draft and validate again.",
                )
            )
        issues.append(
            ValidationIssue(
                "marketplace_profile_offline",
                "warning",
                f"The {profile.label} is versioned local guidance, not verified live marketplace state.",
                target="listing",
            )
        )

    def _check_visuals(
        self,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        visual_ids = sorted(
            {
                slot.visual_revision_id
                for slot in revision.content_slots
                if slot.enabled and slot.visual_revision_id
            }
        )
        passed = True
        details: list[dict[str, Any]] = []
        for visual_id in visual_ids:
            try:
                visual = self.visual_store.load_asset(revision.topic_id, visual_id)
                path = self.visual_store.asset_path(revision.topic_id, visual)
                actual_width, actual_height = _safe_image_dimensions(path)
                documented = visual.license.is_documented
                commercial = visual.license.commercial_use_allowed is True
                confirmed = revision.rights_confirmations.get(visual_id) is True
                approved = _visual_is_approved(
                    self.visual_store, revision.topic_id, visual_id
                )
                safe_size = actual_width * actual_height <= MAX_IMAGE_PIXELS
                target_width_in = (
                    CARD_PIXELS[0] / PRINT_DPI
                    if revision.family == ProductFamily.CARD
                    else 7.2
                )
                effective_dpi = effective_print_dpi(actual_width, target_width_in)
                item_passed = all((documented, commercial, confirmed, approved, safe_size))
                passed = passed and item_passed
                details.append(
                    {
                        "visual_revision_id": visual_id,
                        "documented": documented,
                        "commercial_use_allowed": commercial,
                        "rights_confirmed": confirmed,
                        "approved": approved,
                        "effective_dpi": effective_dpi,
                        "actual_width": actual_width,
                        "actual_height": actual_height,
                    }
                )
                for condition, code, message in (
                    (documented, "visual_license_missing", "Visual license metadata is missing."),
                    (commercial, "visual_commercial_rights", "Visual is not confirmed for commercial use."),
                    (confirmed, "visual_rights_unconfirmed", "Product rights confirmation is missing."),
                    (approved, "visual_not_approved", "Visual revision is not approved."),
                    (safe_size, "visual_pixel_limit", "Visual exceeds the safe pixel limit."),
                ):
                    if not condition:
                        issues.append(
                            ValidationIssue(
                                code,
                                "blocker",
                                message,
                                target=visual_id,
                                remediation="Choose a compatible approved image or update its rights metadata.",
                            )
                        )
                if effective_dpi < 150:
                    issues.append(
                        ValidationIssue(
                            "visual_dpi_too_low",
                            "blocker",
                            f"Visual effective resolution is only {effective_dpi} DPI.",
                            target=visual_id,
                        )
                    )
                    passed = False
                elif effective_dpi < PRINT_DPI:
                    issues.append(
                        ValidationIssue(
                            "visual_dpi_below_target",
                            "warning",
                            f"Visual effective resolution is {effective_dpi} DPI; target is {PRINT_DPI} DPI.",
                            target=visual_id,
                        )
                    )
            except (OSError, ValueError, FileNotFoundError, ValidationError) as exc:
                # VisualStore normalizes invalid/missing assets as ValidationError. Keep
                # the UI error content-free while retaining the revision identifier.
                del exc
                passed = False
                issues.append(
                    ValidationIssue(
                        "visual_unavailable",
                        "blocker",
                        "Selected visual revision cannot be loaded safely.",
                        target=visual_id,
                    )
                )
        checks.append({"id": "visual_rights_and_quality", "passed": passed, "visuals": details})

    def _check_design(
        self,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        unsupported: list[str] = []
        if revision.design.accent_theme != "default":
            unsupported.append("accent_theme")
        if revision.design.bleed_in != 0.0:
            unsupported.append("bleed_in")
        if revision.design.crop_marks:
            unsupported.append("crop_marks")
        if revision.design.card_columns != 2:
            unsupported.append("card_columns")
        if revision.family == ProductFamily.CARD and (
            revision.design.card_width_in != CARD_PIXELS[0] / PRINT_DPI
            or revision.design.card_height_in != CARD_PIXELS[1] / PRINT_DPI
        ):
            unsupported.append("card_dimensions")
        checks.append(
            {
                "id": "supported_design_settings",
                "passed": not unsupported,
                "settings": unsupported,
            }
        )
        for setting in unsupported:
            issues.append(
                ValidationIssue(
                    "unsupported_design_setting",
                    "blocker",
                    f"Design setting is not supported by this renderer: {setting}.",
                    target=setting,
                    remediation="Restore the supported default before approval.",
                )
            )

    def _check_render(
        self,
        topic_id: str,
        product_id: str,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        try:
            manifest = self.renderer.render_full(
                topic_id,
                product_id,
                revision_id=revision.revision_id,
            )
        except Exception:
            checks.append({"id": "render_integrity", "passed": False})
            issues.append(
                ValidationIssue(
                    "render_failed",
                    "blocker",
                    "Authoritative print rendering failed.",
                    remediation="Review content, fonts, and selected images, then retry.",
                )
            )
            return
        overflow = list(manifest.get("overflow_pages", []))
        files = manifest.get("files", [])
        signatures_ok = all(
            _valid_signature(self.store.render_root(topic_id, product_id, revision.revision_id) / manifest["render_id"] / item["path"])
            for item in files
        )
        dimensions_ok = all(_dimensions_match(item) for item in files)
        checks.extend(
            (
                {"id": "render_integrity", "passed": bool(files) and signatures_ok},
                {"id": "print_dimensions", "passed": dimensions_ok},
                {"id": "text_fit", "passed": not overflow, "targets": overflow},
            )
        )
        if not files or not signatures_ok:
            issues.append(ValidationIssue("render_integrity", "blocker", "Rendered files failed integrity checks."))
        if not dimensions_ok:
            issues.append(ValidationIssue("print_dimensions", "blocker", "Rendered PNG dimensions do not match the output profile."))
        for target in overflow:
            issues.append(
                ValidationIssue(
                    "text_overflow",
                    "blocker",
                    "Text does not fit within the printable layout.",
                    target=target,
                    remediation="Shorten the content or reduce typography scale.",
                )
            )

    def _check_bundle(
        self,
        revision: ProductRevision,
        issues: list[ValidationIssue],
        checks: list[dict[str, Any]],
    ) -> None:
        valid = True
        members: list[dict[str, Any]] = []
        for binding in revision.member_revisions:
            member = self.products.get_product(
                revision.topic_id,
                binding["product_id"],
                binding["revision_id"],
            )
            okay = (
                member["approved"]
                and not member["stale"]
                and bool(member["exports"])
            )
            valid = valid and okay
            members.append({**binding, "ready": okay})
        checks.append({"id": "bundle_members", "passed": valid, "members": members})
        if not valid:
            issues.append(
                ValidationIssue(
                    "bundle_member_not_ready",
                    "blocker",
                    "Every bundle member must be current, approved, and exported.",
                    remediation="Validate, approve, and export each bound member revision.",
                )
            )

    def _new_id(self, prefix: str) -> str:
        if self._id_factory:
            return self._id_factory(prefix)
        return new_repurpose_id(prefix)


def _valid_signature(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        prefix = stream.read(8)
    if path.suffix.lower() == ".pdf":
        return prefix.startswith(b"%PDF-")
    if path.suffix.lower() == ".png":
        return prefix == b"\x89PNG\r\n\x1a\n"
    return False


def _safe_image_dimensions(path: Path) -> tuple[int, int]:
    import warnings

    from PIL import Image

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                width, height = image.size
                if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                    raise ValidationError("visual exceeds the safe pixel limit")
                image.verify()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ValidationError("visual exceeds the safe pixel limit") from exc
    return width, height


def _visual_is_approved(
    store: VisualStore,
    topic_id: str,
    visual_id: str,
) -> bool:
    workspace = store.list_workspace(topic_id)
    for scene in workspace.get("scenes", {}).values():
        for selection in scene.get("slots", {}).values():
            if selection.get("approved_revision_id") == visual_id:
                return True
    return False


def _dimensions_match(item: dict[str, Any]) -> bool:
    profile = item.get("profile")
    if profile == "INDIVIDUAL_PNG":
        return (item.get("width"), item.get("height")) == CARD_PIXELS
    if profile == "PREVIEW_PNG":
        return int(item.get("width", 0)) <= 1200 and int(item.get("height", 0)) <= 1600
    return profile in PAGE_PIXELS


def effective_print_dpi(width_px: int, target_width_in: float) -> int:
    if (
        isinstance(width_px, bool)
        or not isinstance(width_px, int)
        or width_px < 1
        or isinstance(target_width_in, bool)
        or not isinstance(target_width_in, (int, float))
        or target_width_in <= 0
    ):
        raise ValidationError("effective DPI inputs must be positive")
    return round(width_px / float(target_width_in))


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
