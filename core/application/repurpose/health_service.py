"""Report whether a project is ready for each repurposing stage."""

from __future__ import annotations


from core.application.repurpose.marketplace import get_marketplace_adapter
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.domain.repurpose import (
    HealthArea,
    ProductHealth,
    ProductRevision,
    QualityMode,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore


PRODUCT_HEALTH_VERSION = "product-health/2"
HEALTH_AREAS = (
    "content",
    "factual",
    "visual",
    "layout",
    "print",
    "rights",
    "buyer",
    "listing",
    "marketplace",
)


class ProductHealthService:
    def __init__(
        self,
        *,
        store: RepurposeStore,
        products: ProductService,
        validator: RepurposeValidationService,
    ) -> None:
        self.store = store
        self.products = products
        self.validator = validator

    def evaluate(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        mode: str = "production",
        render_outputs: bool = True,
    ) -> ProductHealth:
        quality_mode = QualityMode(mode)
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        validation = self.validator.validate(
            topic_id,
            product_id,
            revision_id=revision.revision_id,
            render_outputs=render_outputs,
        )
        codes_by_area: dict[str, list[tuple[str, str]]] = {
            area: [] for area in HEALTH_AREAS
        }
        for issue in validation.issues:
            codes_by_area[_issue_area(issue.code)].append((issue.code, issue.severity))
        self._buyer_checks(revision, codes_by_area)
        self._marketplace_checks(revision, codes_by_area)
        areas = tuple(
            self._area(area, codes_by_area[area], quality_mode) for area in HEALTH_AREAS
        )
        blocker_codes = tuple(
            sorted(
                {
                    code
                    for values in codes_by_area.values()
                    for code, severity in values
                    if severity == "blocker"
                }
            )
        )
        score = round(sum(item.score for item in areas) / len(areas))
        status = (
            "blocked"
            if blocker_codes
            else "ready"
            if all(item.status == "pass" for item in areas)
            else "warning"
        )
        health = ProductHealth(
            product_id=product_id,
            revision_id=revision.revision_id,
            mode=quality_mode,
            areas=areas,
            score=score,
            status=status,
            blocker_codes=blocker_codes,
        )
        self.store.save_product_health(topic_id, health)
        return health

    def _buyer_checks(
        self,
        revision: ProductRevision,
        target: dict[str, list[tuple[str, str]]],
    ) -> None:
        formats = set(revision.listing.file_formats)
        if not formats:
            target["buyer"].append(("buyer.formats_missing", "blocker"))
        if not revision.listing.contents:
            target["buyer"].append(("buyer.contents_missing", "blocker"))
        if "PDF" not in formats and revision.family.value != "bundle":
            target["buyer"].append(("buyer.printable_pdf_missing", "warning"))
        if not revision.listing.printing_instructions.strip():
            target["buyer"].append(("buyer.printing_instructions_missing", "blocker"))
        if (
            "digital" not in revision.listing.usage_notes.casefold()
            and "\u0446\u0438\u0444\u0440\u043e\u0432"
            not in revision.listing.usage_notes.casefold()
        ):
            target["buyer"].append(("buyer.digital_notice_missing", "warning"))

    def _marketplace_checks(
        self,
        revision: ProductRevision,
        target: dict[str, list[tuple[str, str]]],
    ) -> None:
        adapter = get_marketplace_adapter(
            revision.listing.marketplace,
            revision.listing.profile_version,
        )
        for issue in adapter.validate_listing(revision.listing):
            target["marketplace"].append(
                (str(issue["code"]), str(issue["severity"]))
            )
        target["marketplace"].append(("marketplace.offline_profile", "warning"))

    def _area(
        self,
        name: str,
        issues: list[tuple[str, str]],
        mode: QualityMode,
    ) -> HealthArea:
        blockers = {code for code, severity in issues if severity == "blocker"}
        warnings = {code for code, severity in issues if severity == "warning"}
        reason_codes = tuple(sorted(blockers | warnings))
        if blockers:
            return HealthArea(name, 0, "blocked", reason_codes)
        if warnings:
            penalty = {
                QualityMode.DRAFT: 10,
                QualityMode.PRODUCTION: 25,
                QualityMode.PREMIUM: 35,
            }[mode]
            return HealthArea(name, max(0, 100 - penalty * len(warnings)), "warning", reason_codes)
        return HealthArea(name, 100, "pass")


def _issue_area(code: str) -> str:
    if code.startswith(("stale_", "insufficient_")):
        return "content"
    if code.startswith(("unverified_", "edited_fact_", "missing_answer")):
        return "factual"
    if code.startswith("visual_rights") or code.startswith("visual_license") or code.startswith("visual_commercial"):
        return "rights"
    if code.startswith("visual_"):
        return "visual"
    if code.startswith(("text_", "unsupported_design")):
        return "layout"
    if code.startswith(("render_", "print_")):
        return "print"
    if code.startswith("listing_"):
        return "listing"
    if code.startswith("marketplace"):
        return "marketplace"
    if code.startswith("bundle_"):
        return "buyer"
    return "content"
