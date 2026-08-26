from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.application.repurpose.rendering_service import _font, _resampling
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
        draw.text((text_x, 160), _mockup_heading(kind), font=_font(58, True), fill="#172033")
        title_lines = _wrap_title(title, 24)
        draw.multiline_text((text_x, 260), title_lines, font=_font(38, True), fill="#315efb", spacing=10)
        detail = _mockup_detail(kind, experience)
        draw.multiline_text((text_x, 430), detail, font=_font(29), fill="#344054", spacing=14)
        draw.rounded_rectangle((text_x, 930, 1470, 1030), radius=18, fill="#172033")
        draw.text((text_x + 34, 958), "DIGITAL DOWNLOAD", font=_font(28, True), fill="#ffffff")
        destination.write_bytes(_png_bytes(canvas))


def _mockup_heading(kind: str) -> str:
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


def _mockup_detail(kind: str, experience: dict[str, Any]) -> str:
    formats = ", ".join(experience["file_formats"]) or "Digital files"
    sizes = ", ".join(experience["print_sizes"]) or "See included files"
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


def _wrap_title(value: str, width: int) -> str:
    words = value.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return "\n".join(lines[:4])


def _png_bytes(image: Any) -> bytes:
    from io import BytesIO

    stream = BytesIO()
    image.save(stream, format="PNG", optimize=False, compress_level=6)
    return stream.getvalue()
