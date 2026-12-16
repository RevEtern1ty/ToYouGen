"""Build and revise marketplace listing drafts for a product."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.application.repurpose.rendering_service import (
    _draw_fitted_text,
    _font,
    _resampling,
)
from core.domain.repurpose import ProductFamily, ProductRevision
from exceptions.validation import ValidationError


LISTING_STUDIO_VERSION = "listing-studio/2"
MOCKUP_TYPES = (
    "hero",
    "what-included",
    "closeup",
    "formats",
    "feature",
    "print-at-home",
    "digital-notice",
)


class ListingStudioService:
    """Derive buyer copy and deterministic mockups from actual staged artifacts."""

    def build(
        self,
        revision: ProductRevision,
        staging: Path,
        *,
        render_manifest: dict[str, Any] | None,
        member_manifests: list[dict[str, str]],
    ) -> dict[str, Any]:
        source = self._source_preview(staging)
        customer_files = tuple(
            sorted(
                path
                for path in (staging / "customer_files").rglob("*")
                if path.is_file()
            )
        )
        if not customer_files:
            raise ValidationError("buyer experience requires actual customer files")
        page_counts = dict((render_manifest or {}).get("page_counts") or {})
        experience = {
            "schema_version": 2,
            "studio_version": LISTING_STUDIO_VERSION,
            "product_id": revision.product_id,
            "revision_id": revision.revision_id,
            "title": revision.title,
            "digital_product": True,
            "physical_item_included": False,
            "customer_file_count": len(customer_files),
            "customer_files": [
                {
                    "name": path.relative_to(staging / "customer_files").as_posix(),
                    "size_bytes": path.stat().st_size,
                }
                for path in customer_files
            ],
            "file_formats": sorted({path.suffix.lstrip(".").upper() for path in customer_files}),
            "page_counts": page_counts,
            "print_sizes": [
                item
                for item in ("A4", "US Letter")
                if any(item.replace(" ", "-").casefold() in path.name.casefold() for path in customer_files)
            ],
            "member_count": len(member_manifests),
            "printing_instructions": revision.listing.printing_instructions,
            "usage_notes": revision.listing.usage_notes,
            "derived_from_actual_artifacts": True,
        }
        listing_root = staging / "listing"
        listing_root.mkdir(parents=True, exist_ok=True)
        (listing_root / "buyer_experience.json").write_text(
            json.dumps(experience, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        mockup_root = listing_root / "mockups"
        mockup_root.mkdir(parents=True, exist_ok=True)
        mockup_types = list(MOCKUP_TYPES)
        if revision.family == ProductFamily.BUNDLE:
            mockup_types.insert(5, "bundle")
        files: list[dict[str, Any]] = []
        for index, mockup_type in enumerate(mockup_types, start=1):
            destination = mockup_root / f"{index:02d}-{mockup_type}.png"
            self._mockup(
                source,
                destination,
                title=revision.title,
                kind=mockup_type,
                experience=experience,
                language=revision.language,
            )
            files.append(
                {
                    "type": mockup_type,
                    "path": destination.relative_to(staging).as_posix(),
                    "width": 1600,
                    "height": 1200,
                    "source_preview": source.relative_to(staging).as_posix(),
                }
            )
        spec = {
            "schema_version": 2,
            "studio_version": LISTING_STUDIO_VERSION,
            "product_id": revision.product_id,
            "revision_id": revision.revision_id,
            "derived_from_actual_pages": True,
            "mockups": files,
        }
        (listing_root / "mockup_manifest.json").write_text(
            json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return {"buyer_experience": experience, "mockups": spec}

    def _source_preview(self, staging: Path) -> Path:
        candidates = sorted((staging / "previews").rglob("*.png"))
        if not candidates:
            candidates = sorted((staging / "listing" / "members").rglob("*.png"))
        if not candidates:
            candidates = sorted((staging / "customer_files").rglob("*.png"))
        if not candidates:
            raise ValidationError("listing mockups require an actual rendered preview")
        return candidates[0]

    def _mockup(
        self,
        source: Path,
        destination: Path,
        *,
        title: str,
        kind: str,
        experience: dict[str, Any],
        language: str,
    ) -> None:
        from PIL import Image, ImageDraw, ImageFilter

        with Image.open(source) as opened:
            opened.load()
            page = opened.convert("RGB")
        canvas = Image.new("RGB", (1600, 1200), "#eef1f5")
        background = page.resize((1600, 1200), _resampling()).filter(ImageFilter.GaussianBlur(18))
        canvas.paste(background)
        overlay = Image.new("RGBA", canvas.size, (245, 247, 250, 222))
        canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(canvas)
        page.thumbnail((720, 880), _resampling())
        x = 110
        y = (1200 - page.height) // 2
        draw.rounded_rectangle((x - 22, y - 22, x + page.width + 22, y + page.height + 22), radius=24, fill="#ffffff", outline="#cbd5e1", width=4)
        canvas.paste(page, (x, y))
        text_x = 920
        overflow = _draw_fitted_text(
            draw,
            _mockup_heading(kind, language),
            (text_x, 145, 1500, 250),
            _font(58, True),
            "#172033",
            min_size=28,
        )
        overflow = _draw_fitted_text(
            draw,
            title,
            (text_x, 270, 1500, 410),
            _font(38, True),
            "#315efb",
            min_size=22,
        ) or overflow
        detail = _mockup_detail(kind, experience, language)
        overflow = _draw_fitted_text(
            draw,
            detail,
            (text_x, 445, 1500, 860),
            _font(29),
            "#344054",
            min_size=20,
        ) or overflow
        draw.rounded_rectangle((text_x, 930, 1470, 1030), radius=18, fill="#172033")
        overflow = _draw_fitted_text(
            draw,
            "\u0426\u0418\u0424\u0420\u041e\u0412\u0410\u042f \u0417\u0410\u0413\u0420\u0423\u0417\u041a\u0410"
            if language.casefold().startswith("ru")
            else "DIGITAL DOWNLOAD",
            (text_x + 34, 950, 1436, 1014),
            _font(28, True),
            "#ffffff",
            min_size=20,
        ) or overflow
        if overflow:
            raise ValidationError("listing mockup text overflow")
        destination.write_bytes(_png_bytes(canvas))


def _mockup_heading(kind: str, language: str) -> str:
    if language.casefold().startswith("ru"):
        return {
            "hero": "\u041f\u0435\u0447\u0430\u0442\u043d\u044b\u0439 \u0443\u0447\u0435\u0431\u043d\u044b\u0439 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b",
            "what-included": "\u0427\u0442\u043e \u0432\u0445\u043e\u0434\u0438\u0442 \u0432 \u043a\u043e\u043c\u043f\u043b\u0435\u043a\u0442",
            "closeup": "\u0424\u0440\u0430\u0433\u043c\u0435\u043d\u0442 \u0440\u0435\u0430\u043b\u044c\u043d\u043e\u0439 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u044b",
            "formats": "\u0424\u0430\u0439\u043b\u044b \u0438 \u0444\u043e\u0440\u043c\u0430\u0442\u044b",
            "feature": "\u0421\u043e\u0437\u0434\u0430\u043d\u043e \u0434\u043b\u044f \u043f\u043e\u043d\u044f\u0442\u043d\u043e\u0433\u043e \u043e\u0431\u0443\u0447\u0435\u043d\u0438\u044f",
            "bundle": "\u041a\u043e\u043c\u043f\u043b\u0435\u043a\u0442 \u0442\u043e\u0447\u043d\u044b\u0445 \u0440\u0435\u0434\u0430\u043a\u0446\u0438\u0439",
            "print-at-home": "\u041f\u0435\u0447\u0430\u0442\u044c \u0434\u043e\u043c\u0430",
            "digital-notice": "\u0426\u0438\u0444\u0440\u043e\u0432\u043e\u0439 \u0442\u043e\u0432\u0430\u0440",
        }[kind]
    return {
        "hero": "Printable learning resource",
        "what-included": "What is included",
        "closeup": "Actual page close-up",
        "formats": "Files and formats",
        "feature": "Designed for clear learning",
        "bundle": "Exact-revision bundle",
        "print-at-home": "Print at home",
        "digital-notice": "Digital product notice",
    }[kind]


def _mockup_detail(
    kind: str,
    experience: dict[str, Any],
    language: str,
) -> str:
    formats = ", ".join(experience["file_formats"]) or "Digital files"
    sizes = ", ".join(experience["print_sizes"]) or "See included files"
    if language.casefold().startswith("ru"):
        sizes = ", ".join(experience["print_sizes"]) or "\u0421\u043c. \u0444\u0430\u0439\u043b\u044b \u0432 \u043a\u043e\u043c\u043f\u043b\u0435\u043a\u0442\u0435"
        return {
            "hero": "\u041f\u0440\u0435\u0434\u043f\u0440\u043e\u0441\u043c\u043e\u0442\u0440 \u0440\u0435\u0430\u043b\u044c\u043d\u043e\u0439\n\u0441\u0442\u0440\u0430\u043d\u0438\u0446\u044b \u0438\u0437 \u043a\u043e\u043c\u043f\u043b\u0435\u043a\u0442\u0430.",
            "what-included": f"\u0424\u0430\u0439\u043b\u043e\u0432 \u0434\u043b\u044f \u043f\u043e\u043a\u0443\u043f\u0430\u0442\u0435\u043b\u044f: {experience['customer_file_count']}\n\u0424\u043e\u0440\u043c\u0430\u0442\u044b: {formats}",
            "closeup": "\u0422\u0438\u043f\u043e\u0433\u0440\u0430\u0444\u0438\u043a\u0430, \u0438\u043d\u0442\u0435\u0440\u0432\u0430\u043b\u044b \u0438 \u0433\u0440\u0430\u0444\u0438\u043a\u0430\n\u0438\u0437 \u0440\u0435\u0430\u043b\u044c\u043d\u043e\u0433\u043e \u0440\u0435\u043d\u0434\u0435\u0440\u0430.",
            "formats": f"\u0424\u043e\u0440\u043c\u0430\u0442\u044b: {formats}\n\u0420\u0430\u0437\u043c\u0435\u0440\u044b: {sizes}",
            "feature": "\u041f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0439 \u043a\u043e\u043d\u0442\u0435\u043d\u0442\n\u041a\u043e\u043c\u043f\u043e\u0437\u0438\u0446\u0438\u044f \u0434\u043b\u044f \u043f\u0435\u0447\u0430\u0442\u0438\n\u041f\u043e\u043d\u044f\u0442\u043d\u044b\u0435 \u0438\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u0438",
            "bundle": f"\u041f\u0440\u043e\u0434\u0443\u043a\u0442\u043e\u0432 \u0432 \u0442\u043e\u0447\u043d\u044b\u0445 \u0440\u0435\u0434\u0430\u043a\u0446\u0438\u044f\u0445: {experience['member_count']}\n\u0432 \u043e\u0434\u043d\u043e\u0439 \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0435.",
            "print-at-home": f"\u0420\u0430\u0437\u043c\u0435\u0440\u044b: {sizes}\n\u041f\u0435\u0447\u0430\u0442\u0430\u0439\u0442\u0435 \u0432 \u043c\u0430\u0441\u0448\u0442\u0430\u0431\u0435 100%.",
            "digital-notice": "\u0424\u0438\u0437\u0438\u0447\u0435\u0441\u043a\u0438\u0439 \u0442\u043e\u0432\u0430\u0440 \u043d\u0435 \u0434\u043e\u0441\u0442\u0430\u0432\u043b\u044f\u0435\u0442\u0441\u044f.\n\u0424\u0430\u0439\u043b\u044b \u043f\u0435\u0440\u0435\u0434\u0430\u044e\u0442\u0441\u044f \u0432 \u0446\u0438\u0444\u0440\u043e\u0432\u043e\u043c \u0432\u0438\u0434\u0435.",
        }[kind]
    return {
        "hero": "A deterministic preview of the\nactual product page included.",
        "what-included": f"{experience['customer_file_count']} customer files\nFormats: {formats}",
        "closeup": "Typography, spacing, and artwork\nshown from the rendered product.",
        "formats": f"Formats: {formats}\nPrint sizes: {sizes}",
        "feature": "Reviewed content\nPrint-ready page composition\nClear customer instructions",
        "bundle": f"{experience['member_count']} exact approved products\ncombined in one download.",
        "print-at-home": f"Print sizes: {sizes}\nPrint at actual size.",
        "digital-notice": "No physical item will be shipped.\nFiles are delivered digitally.",
    }[kind]


def _png_bytes(image: Any) -> bytes:
    from io import BytesIO

    stream = BytesIO()
    image.save(stream, format="PNG", optimize=False, compress_level=6)
    return stream.getvalue()
