"""Render product pages and previews for the requested print formats."""

from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from core.application.repurpose.product_service import ProductService
from core.application.repurpose.composition_service import CompositionService
from core.application.visuals.visual_store import VisualStore
from core.domain.repurpose import (
    CompositionDocument,
    ProductFamily,
    ProductRevision,
    ProductVariant,
    get_design_template,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_bytes,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


REPURPOSE_RENDERER_VERSION = "repurpose-pillow-fpdf/2"
PRINT_DPI = 300
PAGE_PIXELS = {
    "A4_PDF": (2480, 3508),
    "US_LETTER_PDF": (2550, 3300),
}
CARD_PIXELS = (1050, 1500)
MAX_IMAGE_PIXELS = 80_000_000


@dataclass(frozen=True)
class RenderedPage:
    path: Path
    width: int
    height: int
    overflow: bool


class RepurposeRenderingService:
    """Authoritative deterministic backend renderer for print and previews."""

    def __init__(
        self,
        *,
        store: RepurposeStore | None = None,
        products: ProductService | None = None,
        visual_store: VisualStore | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store or RepurposeStore()
        self.products = products or ProductService(store=self.store)
        self.visual_store = visual_store or VisualStore(
            output_dir=self.store.output_dir
        )
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.compositions = CompositionService()

    def render_preview(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        profile: str = "A4_PDF",
        page: int = 1,
        variant_id: str | None = None,
    ) -> dict[str, Any]:
        if profile not in PAGE_PIXELS:
            raise ValidationError("preview profile must be A4_PDF or US_LETTER_PDF")
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        if revision.family == ProductFamily.BUNDLE:
            raise ValidationError("bundles do not have rendered page previews")
        variant = self._load_variant(topic_id, product_id, revision, variant_id)
        _validate_variant_profile(variant, profile)
        width, height = _profile_pixels(profile, revision.design.orientation)
        composition = self.compositions.compose(
            revision,
            width_px=width,
            height_px=height,
            profile=profile,
            variant=variant,
        )
        self.store.save_product_composition(topic_id, composition)
        page_count = len(composition.pages)
        if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= page_count:
            raise ValidationError(f"preview page must be between 1 and {page_count}")
        image, overflow = self._render_page(
            revision, page - 1, width, height, composition=composition
        )
        preview_width = 960
        preview_height = round(height * preview_width / width)
        preview = image.resize((preview_width, preview_height), _resampling())
        path = self.store.preview_path(
            topic_id,
            product_id,
            revision.revision_id,
            profile,
            page,
            variant_id=composition.variant_id,
        )
        atomic_write_bytes(path, _png_bytes(preview, dpi=144))
        log(
            "[REPURPOSE] preview rendered | "
            f"Topic={topic_id} | Product={product_id} | Revision={revision.revision_id}"
        )
        return {
            "schema_version": 1,
            "product_id": product_id,
            "revision_id": revision.revision_id,
            "profile": profile,
            "page": page,
            "page_count": page_count,
            "width": preview_width,
            "height": preview_height,
            "overflow": overflow,
            "variant_id": composition.variant_id,
            "composition_id": composition.composition_id,
            "composition_sha256": composition.composition_sha256,
            "cache_path": path,
        }

    def render_full(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        profiles: Iterable[str] | None = None,
        variant_id: str | None = None,
    ) -> dict[str, Any]:
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        if revision.family == ProductFamily.BUNDLE:
            raise ValidationError("bundle rendering is performed during export")
        variant = self._load_variant(topic_id, product_id, revision, variant_id)
        requested_values = tuple(profiles or revision.output_profiles)
        if variant is not None and profiles is None:
            page_profile = "A4_PDF" if variant.page_size == "A4" else "US_LETTER_PDF"
            requested_values = tuple(
                item
                for item in requested_values
                if item not in PAGE_PIXELS or item == page_profile
            )
            if variant.options.get("card_mode") in {"front_only", "front_back"}:
                requested_values = tuple(
                    item for item in requested_values if item != "INDIVIDUAL_PNG"
                )
        requested = tuple(dict.fromkeys(requested_values))
        supported = {"A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"}
        unknown = sorted(set(requested) - supported)
        if unknown:
            raise ValidationError(f"unsupported render profiles: {', '.join(unknown)}")
        if variant is not None:
            page_profile = "A4_PDF" if variant.page_size == "A4" else "US_LETTER_PDF"
            mismatched = [item for item in requested if item in PAGE_PIXELS and item != page_profile]
            if mismatched:
                raise ValidationError("render profile does not match the selected variant page size")
        compositions: dict[str, CompositionDocument] = {}
        for profile in requested:
            source_profile = (
                profile
                if profile in PAGE_PIXELS
                else (
                    "A4_PDF"
                    if variant is None or variant.page_size == "A4"
                    else "US_LETTER_PDF"
                )
            )
            width, height = _profile_pixels(source_profile, revision.design.orientation)
            compositions[profile] = self.compositions.compose(
                revision,
                width_px=width,
                height_px=height,
                profile=source_profile,
                variant=variant,
            )
        render_key = hashlib.sha256(
            json.dumps(
                {
                    "revision_sha256": revision.revision_sha256,
                    "profiles": requested,
                    "renderer": REPURPOSE_RENDERER_VERSION,
                    "variant": variant.to_dict() if variant else None,
                    "compositions": {
                        key: value.composition_sha256 for key, value in compositions.items()
                    },
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:16]
        root = self.store.render_root(topic_id, product_id, revision.revision_id)
        target = root / f"render_{render_key}"
        manifest_path = target / "render_manifest.json"
        if manifest_path.is_file():
            cached = _read_json(manifest_path)
            if _manifest_files_valid(target, cached):
                return cached

        created_at = _timestamp(self._clock())

        def build(staging: Path) -> None:
            files: list[dict[str, Any]] = []
            overflow_pages: list[str] = []
            for profile in requested:
                if profile in PAGE_PIXELS:
                    width, height = _profile_pixels(
                        profile, revision.design.orientation
                    )
                    page_dir = staging / "internal" / profile
                    composition = compositions[profile]
                    self.store.save_product_composition(topic_id, composition)
                    pages = self._write_pages(
                        revision,
                        page_dir,
                        width,
                        height,
                        composition=composition,
                    )
                    filename = (
                        "printable-a4.pdf"
                        if profile == "A4_PDF"
                        else "printable-us-letter.pdf"
                    )
                    output = staging / "customer_files" / filename
                    output.parent.mkdir(parents=True, exist_ok=True)
                    _write_pdf(
                        output,
                        pages,
                        profile,
                        revision=revision,
                        composition=composition,
                    )
                    files.append(_file_entry(output, staging, profile, PRINT_DPI))
                    overflow_pages.extend(
                        f"{profile}:{index + 1}"
                        for index, page in enumerate(pages)
                        if page.overflow
                    )
                elif profile == "INDIVIDUAL_PNG":
                    card_dir = staging / "customer_files" / "individual-cards"
                    card_dir.mkdir(parents=True, exist_ok=True)
                    composition = compositions[profile]
                    card_slots = _composition_slots(revision, composition)
                    for index, slot in enumerate(card_slots, start=1):
                        image, overflow = self._render_card(
                            revision,
                            slot,
                            *CARD_PIXELS,
                            template_id=composition.theme_id,
                            card_number=index,
                        )
                        output = card_dir / f"card-{index:03d}.png"
                        output.write_bytes(_png_bytes(image, dpi=PRINT_DPI))
                        files.append(
                            _file_entry(output, staging, profile, PRINT_DPI)
                        )
                        if overflow:
                            overflow_pages.append(f"{profile}:{index}")
                elif profile == "PREVIEW_PNG":
                    composition = compositions[profile]
                    width = composition.pages[0].width_px
                    height = composition.pages[0].height_px
                    self.store.save_product_composition(topic_id, composition)
                    image, overflow = self._render_page(
                        revision, 0, width, height, composition=composition
                    )
                    image.thumbnail((1200, 1600), _resampling())
                    output = staging / "previews" / "print-preview-page-001.png"
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(_png_bytes(image, dpi=144))
                    files.append(_file_entry(output, staging, profile, 144))
                    if overflow:
                        overflow_pages.append("PREVIEW_PNG:1")
            font_path = _font_path(False)
            manifest = {
                "schema_version": 1,
                "renderer_version": REPURPOSE_RENDERER_VERSION,
                "render_id": f"render_{render_key}",
                "topic_id": topic_id,
                "product_id": product_id,
                "revision_id": revision.revision_id,
                "revision_sha256": revision.revision_sha256,
                "created_at": created_at,
                "profiles": list(requested),
                "variant_id": variant.variant_id if variant else "default",
                "composition_snapshots": {
                    key: {
                        "composition_id": value.composition_id,
                        "composition_sha256": value.composition_sha256,
                    }
                    for key, value in compositions.items()
                },
                "page_counts": {
                    key: len(value.pages) for key, value in compositions.items()
                },
                "color_space": "sRGB",
                "print_dpi": PRINT_DPI,
                "font": {
                    "name": "Unicode Sans",
                    "filename": font_path.name,
                    "sha256": _sha256_file(font_path),
                },
                "overflow_pages": overflow_pages,
                "files": files,
            }
            (staging / "render_manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        atomic_publish_directory(target, build, replace_existing=True)
        manifest = _read_json(manifest_path)
        log(
            "[REPURPOSE] full render completed | "
            f"Topic={topic_id} | Product={product_id} | Render={manifest['render_id']} | "
            f"Files={len(manifest['files'])}"
        )
        return manifest

    def _write_pages(
        self,
        revision: ProductRevision,
        directory: Path,
        width: int,
        height: int,
        *,
        composition: CompositionDocument,
    ) -> list[RenderedPage]:
        directory.mkdir(parents=True, exist_ok=True)
        count = len(composition.pages)
        pages: list[RenderedPage] = []
        for index in range(count):
            image, overflow = self._render_page(
                revision, index, width, height, composition=composition
            )
            path = directory / f"page_{index + 1:03d}.png"
            path.write_bytes(_png_bytes(image, dpi=PRINT_DPI))
            pages.append(RenderedPage(path, width, height, overflow))
        return pages

    def _page_count(self, revision: ProductRevision) -> int:
        enabled = sum(slot.enabled for slot in revision.content_slots)
        if revision.family == ProductFamily.CARD:
            return max(1, math.ceil(enabled / 4))
        if revision.family == ProductFamily.POSTER:
            return 1
        if revision.family == ProductFamily.DOCUMENT:
            return max(2, 1 + enabled)
        if revision.family == ProductFamily.ACTIVITY:
            return 2
        return 1

    def _render_page(
        self,
        revision: ProductRevision,
        page_index: int,
        width: int,
        height: int,
        *,
        composition: CompositionDocument | None = None,
    ):
        from PIL import Image, ImageDraw

        page_spec = composition.pages[page_index] if composition else None
        template = get_design_template(
            composition.theme_id if composition else revision.design.template_id
        )
        colors = _colors(template.tokens)
        image = Image.new("RGB", (width, height), colors["background"])
        draw = ImageDraw.Draw(image)
        margin = max(round(revision.design.safe_margin_in * PRINT_DPI), 80)
        draw.rounded_rectangle(
            (margin, margin, width - margin, height - margin),
            radius=32,
            fill=colors["surface"],
            outline=colors["border"],
            width=max(2, int(template.tokens.get("border_width", 2))),
        )
        density = (
            str(page_spec.options.get("density") or revision.design.text_density)
            if page_spec and composition and composition.variant_id != "default"
            else revision.design.text_density
        )
        density_font = {"airy": 1.04, "comfortable": 1.0, "compact": 0.9}[density]
        spacing_scale = float(template.tokens.get("spacing_scale", 1.0)) * {
            "airy": 1.16,
            "comfortable": 1.0,
            "compact": 0.84,
        }[density]
        title_font = _font(
            max(
                44,
                round(
                    width
                    * 0.035
                    * revision.design.typography_scale
                    * density_font
                    * float(template.tokens.get("title_scale", 1.0))
                ),
            ),
            True,
        )
        body_font = _font(
            max(
                28,
                round(
                    width
                    * 0.018
                    * revision.design.typography_scale
                    * density_font
                    * float(template.tokens.get("body_scale", 1.0))
                ),
            )
        )
        small_font = _font(
            max(22, round(width * 0.013 * revision.design.typography_scale))
        )
        title_y = margin + 70
        title_bottom = title_y + max(130, round(height * 0.065))
        overflow = _draw_fitted_text(
            draw,
            revision.title,
            (margin + 80, title_y, width - margin - 80, title_bottom),
            title_font,
            colors["text"],
            min_size=26,
        )
        content_top = title_bottom + round(45 * spacing_scale)
        footer_height = 100 if revision.design.footer else 35
        content_bottom = height - margin - footer_height
        enabled = (
            _composition_slots(revision, composition, page_index=page_index)
            if composition
            else [slot for slot in revision.content_slots if slot.enabled]
        )
        mode = str(page_spec.options.get("mode") or "") if page_spec else ""
        audience = str(page_spec.options.get("audience") or "general") if page_spec else "general"
        language = (
            str(page_spec.options.get("language") or revision.language)
            if page_spec and composition and composition.variant_id != "default"
            else revision.language
        )
        if audience != "general":
            audience_label = (
                "\u0410\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f" if language.casefold().startswith("ru") else "Audience"
            )
            draw.text(
                (margin + 80, margin + 28),
                f"{audience_label}: {_audience_name(audience, language)}",
                font=small_font,
                fill=colors["muted_text"],
            )

        if revision.family == ProductFamily.CARD:
            page_slots = enabled if composition else enabled[page_index * 4 : page_index * 4 + 4]
            gap = max(24, round(45 * spacing_scale))
            cell_width = (width - 2 * margin - 160 - gap) // 2
            cell_height = (content_bottom - content_top - gap) // 2
            for index, slot in enumerate(page_slots):
                x = margin + 80 + (index % 2) * (cell_width + gap)
                y = content_top + (index // 2) * (cell_height + gap)
                did_overflow = self._draw_slot(
                    draw,
                    revision,
                    slot,
                    (x, y, x + cell_width, y + cell_height),
                    colors,
                )
                overflow = overflow or did_overflow
                draw.text(
                    (x + cell_width - 70, y + 22),
                    str(slot.order),
                    font=small_font,
                    fill=colors["muted_text"],
                )
        elif revision.family == ProductFamily.POSTER:
            count = max(1, len(enabled))
            if mode == "horizontal_timeline":
                line_y = (content_top + content_bottom) // 2
                draw.line((margin + 100, line_y, width - margin - 100, line_y), fill=colors["accent"], width=12)
                step = (width - 2 * margin - 200) / max(1, count - 1)
                for index, slot in enumerate(enabled):
                    x = round(margin + 100 + index * step)
                    draw.ellipse((x - 18, line_y - 18, x + 18, line_y + 18), fill=colors["accent"])
                    y1, y2 = (content_top, line_y - 35) if index % 2 == 0 else (line_y + 35, content_bottom)
                    label = slot.provenance.get("date_label") or str(index + 1)
                    timeline_title = f"{label} - {slot.title}"
                    overflow = _draw_fitted_text(draw, timeline_title, (max(margin, x - 180), y1, min(width - margin, x + 180), y2), body_font, colors["text"], min_size=18) or overflow
            else:
                row_height = (content_bottom - content_top) // count
                for index, slot in enumerate(enabled):
                    y = content_top + index * row_height
                    line_x = width // 2 if mode == "museum_timeline" else margin + 125
                    draw.line((line_x, y + 20, line_x, y + row_height), fill=colors["accent"], width=12)
                    label = slot.provenance.get("date_label") or str(index + 1)
                    text_left = (margin + 100 if index % 2 == 0 else line_x + 60) if mode == "museum_timeline" else margin + 480
                    text_right = (line_x - 60 if index % 2 == 0 else width - margin - 100) if mode == "museum_timeline" else width - margin - 90
                    draw.text((line_x + 35, y + 20), str(label), font=small_font, fill=colors["accent"])
                    overflow = _draw_fitted_text(draw, slot.title, (text_left, y + 15, text_right, y + row_height - 5), title_font, colors["text"], min_size=22) or overflow
        elif revision.family == ProductFamily.DOCUMENT:
            if page_index == 0:
                cover_visual = next(
                    (
                        slot.visual_revision_id
                        for slot in revision.content_slots
                        if slot.enabled and slot.visual_revision_id
                    ),
                    None,
                )
                cover_top = content_top + 80
                cover_bottom = round(content_top + (content_bottom - content_top) * 0.62)
                if cover_visual:
                    self._draw_visual(
                        draw,
                        revision.topic_id,
                        cover_visual,
                        (margin + 100, cover_top, width - margin - 100, cover_bottom),
                        revision.design.image_crop,
                        colors,
                    )
                else:
                    draw.rounded_rectangle(
                        (margin + 100, cover_top, width - margin - 100, cover_bottom),
                        radius=28,
                        fill=colors["background"],
                        outline=colors["border"],
                        width=4,
                    )
                    empty_visual_label = (
                        "\u0422\u0415\u041a\u0421\u0422\u041e\u0412\u041e\u0415 \u0418\u0417\u0414\u0410\u041d\u0418\u0415 \u2022 \u0411\u0415\u0417 \u041e\u0411\u041b\u041e\u0416\u041a\u0418"
                        if language.casefold().startswith("ru")
                        else "TEXT-ONLY EDITION \u2022 NO COVER VISUAL SELECTED"
                    )
                    overflow = _draw_fitted_text(
                        draw,
                        empty_visual_label,
                        (margin + 220, cover_top + 120, width - margin - 220, cover_bottom - 120),
                        title_font,
                        colors["muted_text"],
                        min_size=22,
                    ) or overflow
                subtitle = revision.listing.short_summary
                overflow = _draw_fitted_text(
                    draw,
                    subtitle,
                    (margin + 100, cover_bottom + 80, width - margin - 100, cover_bottom + 310),
                    body_font,
                    colors["muted_text"],
                    min_size=24,
                )
                count_label = (
                    f"{len(revision.content_slots)} "
                    "\u041f\u0420\u041e\u0412\u0415\u0420\u0415\u041d\u041d\u042b\u0425 "
                    "\u041c\u0410\u0422\u0415\u0420\u0418\u0410\u041b\u041e\u0412"
                    if language.casefold().startswith("ru")
                    else f"{len(revision.content_slots)} REVIEWED ITEMS"
                )
                draw.rounded_rectangle(
                    (margin + 100, content_bottom - 230, width - margin - 100, content_bottom - 80),
                    radius=24,
                    fill=colors["accent"],
                )
                overflow = _draw_fitted_text(
                    draw,
                    count_label,
                    (margin + 145, content_bottom - 200, width - margin - 145, content_bottom - 105),
                    small_font,
                    colors["surface"],
                    min_size=18,
                ) or overflow
            else:
                slot = enabled[0]
                if mode:
                    draw.text(
                        (margin + 100, content_top - 34),
                        _section_name(mode, language),
                        font=small_font,
                        fill=colors["muted_text"],
                    )
                title_end = content_top + 260
                overflow = _draw_fitted_text(
                    draw,
                    slot.title,
                    (margin + 100, content_top, width - margin - 100, title_end),
                    title_font,
                    colors["accent"],
                    min_size=26,
                )
                body_top = title_end + 70
                if slot.visual_revision_id:
                    visual_bottom = min(
                        content_bottom - 520,
                        body_top + round((content_bottom - body_top) * 0.5),
                    )
                    self._draw_visual(
                        draw,
                        revision.topic_id,
                        slot.visual_revision_id,
                        (margin + 100, body_top, width - margin - 100, visual_bottom),
                        revision.design.image_crop,
                        colors,
                    )
                    body_top = visual_bottom + 70
                draw.rounded_rectangle(
                    (margin + 100, body_top, width - margin - 100, content_bottom - 150),
                    radius=24,
                    fill=colors["background"],
                    outline=colors["border"],
                    width=3,
                )
                overflow = _draw_fitted_text(
                    draw,
                    slot.body,
                    (margin + 150, body_top + 55, width - margin - 150, content_bottom - 250),
                    body_font,
                    colors["text"],
                    min_size=22,
                ) or overflow
                source_count = len(slot.provenance.get("source_refs") or [])
                source_label = (
                    f"\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u0438: {source_count}"
                    if language.casefold().startswith("ru")
                    else f"Source references: {source_count}"
                )
                draw.text(
                    (margin + 150, content_bottom - 220),
                    source_label,
                    font=small_font,
                    fill=colors["muted_text"],
                )
        elif revision.family == ProductFamily.ACTIVITY:
            russian = language.casefold().startswith("ru")
            heading = (
                ("\u0417\u0430\u0434\u0430\u043d\u0438\u0435" if russian else "Matching worksheet")
                if mode == "matching_worksheet"
                else ("\u041e\u0442\u0432\u0435\u0442\u044b" if russian else "Answer key")
                if mode == "answer_key" or (not composition and page_index)
                else ("\u0412\u043e\u043f\u0440\u043e\u0441\u044b" if russian else "Questions")
            )
            overflow = _draw_fitted_text(
                draw,
                heading,
                (margin + 80, content_top, width - margin - 80, content_top + 120),
                title_font,
                colors["accent"],
                min_size=26,
            ) or overflow
            y = content_top + 150
            choice_slots = enabled[3:] + enabled[:3]
            choice_letters = {
                slot.knowledge_id: chr(65 + index)
                for index, slot in enumerate(choice_slots)
            }
            if mode == "matching_worksheet":
                instruction = (
                    "\u0421\u043e\u043e\u0442\u043d\u0435\u0441\u0438\u0442\u0435 "
                    "\u043a\u0430\u0436\u0434\u044b\u0439 \u0432\u043e\u043f\u0440\u043e\u0441 "
                    "\u0441 \u043e\u0442\u0432\u0435\u0442\u043e\u043c "
                    "\u0441\u043f\u0440\u0430\u0432\u0430."
                    if russian
                    else "Match each prompt with one answer from the choice bank."
                )
                draw.text(
                    (margin + 100, y),
                    instruction,
                    font=small_font,
                    fill=colors["muted_text"],
                )
                y += 90
                column_gap = 80
                column_width = (width - 2 * margin - 200 - column_gap) // 2
                row_height = max(120, (content_bottom - y) // max(1, len(enabled)))
                for index, (prompt, choice) in enumerate(
                    zip(enabled, choice_slots, strict=True), start=1
                ):
                    row_y = y + (index - 1) * row_height
                    overflow = _draw_fitted_text(
                        draw,
                        f"{index}. {prompt.title}\n____",
                        (margin + 100, row_y, margin + 100 + column_width, row_y + row_height - 12),
                        body_font,
                        colors["text"],
                        min_size=18,
                    ) or overflow
                    overflow = _draw_fitted_text(
                        draw,
                        f"{chr(64 + index)}. {choice.answer or choice.body}",
                        (margin + 100 + column_width + column_gap, row_y, width - margin - 100, row_y + row_height - 12),
                        body_font,
                        colors["text"],
                        min_size=18,
                    ) or overflow
                return image, overflow
            for index, slot in enumerate(enabled, start=1):
                value = slot.answer if mode == "answer_key" or (not composition and page_index) else slot.title
                if mode == "answer_key" and value:
                    value = f"{choice_letters[slot.knowledge_id]} - {value}"
                if (mode == "answer_key" or (not composition and page_index)) and not value:
                    value = (
                        "[\u041e\u0442\u0432\u0435\u0442 \u043d\u0435 \u0443\u043a\u0430\u0437\u0430\u043d]"
                        if russian
                        else "[Missing answer]"
                    )
                box_height = max(110, (content_bottom - y) // max(1, len(enabled) - index + 1))
                overflow = _draw_fitted_text(
                    draw,
                    f"{index}. {value}",
                    (margin + 100, y, width - margin - 100, y + box_height - 18),
                    body_font,
                    colors["text"],
                    min_size=20,
                ) or overflow
                y += box_height
        if revision.design.footer:
            overflow = _draw_fitted_text(
                draw,
                revision.design.footer,
                (margin + 80, height - margin - 78, width - margin - 80, height - margin - 18),
                small_font,
                colors["muted_text"],
                min_size=16,
            ) or overflow
        return image, overflow

    def _load_variant(
        self,
        topic_id: str,
        product_id: str,
        revision: ProductRevision,
        variant_id: str | None,
    ) -> ProductVariant | None:
        if not variant_id or variant_id == "default":
            return None
        state = self.store.load_engine_state(topic_id)
        if state is None:
            raise ValidationError("product variant not found")
        variant = next((item for item in state.variants if item.variant_id == variant_id), None)
        if variant is None or variant.product_id != product_id:
            raise ValidationError("product variant not found")
        if variant.base_revision_id != revision.revision_id:
            raise ValidationError("product variant is stale for this revision")
        return variant

    def _render_card(
        self,
        revision: ProductRevision,
        slot,
        width: int,
        height: int,
        *,
        template_id: str | None = None,
        card_number: int | None = None,
    ):
        from PIL import Image, ImageDraw

        template = get_design_template(template_id or revision.design.template_id)
        colors = _colors(template.tokens)
        image = Image.new("RGB", (width, height), colors["background"])
        draw = ImageDraw.Draw(image)
        overflow = self._draw_slot(
            draw, revision, slot, (55, 55, width - 55, height - 55), colors
        )
        if card_number is not None:
            draw.text(
                (width - 115, 75),
                str(card_number),
                font=_font(26),
                fill=colors["muted_text"],
            )
        return image, overflow

    def _draw_slot(self, draw, revision, slot, box, colors: dict[str, str]) -> bool:
        x1, y1, x2, y2 = box
        draw.rounded_rectangle(
            box, radius=24, fill=colors["surface"], outline=colors["border"], width=4
        )
        padding = max(30, round((x2 - x1) * 0.055))
        title_font = _font(max(30, round((x2 - x1) * 0.06)), True)
        body_font = _font(max(22, round((x2 - x1) * 0.035)))
        top = y1 + padding
        if slot.visual_revision_id and revision.design.image_emphasis != "none":
            image_height = round((y2 - y1) * (0.42 if revision.design.image_emphasis == "image_forward" else 0.31))
            self._draw_visual(
                draw,
                revision.topic_id,
                slot.visual_revision_id,
                (x1 + padding, top, x2 - padding, top + image_height),
                revision.design.image_crop,
                colors,
            )
            top += image_height + padding
        title_height = round((y2 - top) * 0.32)
        overflow = _draw_fitted_text(
            draw,
            slot.title,
            (x1 + padding, top, x2 - padding, top + title_height),
            title_font,
            colors["accent"],
            min_size=20,
        )
        overflow = _draw_fitted_text(
            draw,
            slot.body,
            (x1 + padding, top + title_height + 15, x2 - padding, y2 - padding),
            body_font,
            colors["text"],
            min_size=18,
        ) or overflow
        return overflow

    def _draw_visual(self, draw, topic_id: str, revision_id: str, box, crop, colors):
        import warnings

        from PIL import Image, ImageOps

        try:
            revision = self.visual_store.load_asset(topic_id, revision_id)
            if revision.media_type != "image":
                raise ValidationError("print products require still images")
            if revision.width * revision.height > MAX_IMAGE_PIXELS:
                raise ValidationError("visual exceeds safe pixel limit")
            path = self.visual_store.asset_path(topic_id, revision)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with Image.open(path) as source:
                        if source.width * source.height > MAX_IMAGE_PIXELS:
                            raise ValidationError("visual exceeds safe pixel limit")
                        source.load()
                        source = ImageOps.exif_transpose(source).convert("RGB")
                        size = (max(1, box[2] - box[0]), max(1, box[3] - box[1]))
                        if crop in {"contain", "none"}:
                            fitted = ImageOps.contain(source, size, _resampling())
                            if (
                                crop == "none"
                                and source.width <= size[0]
                                and source.height <= size[1]
                            ):
                                fitted = source.copy()
                        else:
                            fitted = ImageOps.fit(source, size, _resampling())
                        x = box[0] + (size[0] - fitted.width) // 2
                        y = box[1] + (size[1] - fitted.height) // 2
                        draw._image.paste(fitted, (x, y))
            except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
                raise ValidationError("visual exceeds safe pixel limit") from exc
        except (OSError, ValidationError, ValueError):
            draw.rectangle(box, fill=colors["background"], outline=colors["border"])
            draw.line((box[0], box[1], box[2], box[3]), fill=colors["border"], width=3)
            draw.line((box[2], box[1], box[0], box[3]), fill=colors["border"], width=3)


def _colors(tokens: dict[str, Any]) -> dict[str, str]:
    return {
        "background": str(tokens.get("background", "#f7f9fc")),
        "surface": str(tokens.get("surface", "#ffffff")),
        "text": str(tokens.get("text", "#172033")),
        "muted_text": str(tokens.get("muted_text", "#667085")),
        "accent": str(tokens.get("accent", "#315efb")),
        "border": str(tokens.get("border", "#d0d5dd")),
    }


def _composition_slots(
    revision: ProductRevision,
    composition: CompositionDocument,
    *,
    page_index: int | None = None,
) -> list[Any]:
    slots = {item.slot_id: item for item in revision.content_slots if item.enabled}
    pages = (
        (composition.pages[page_index],)
        if page_index is not None
        else composition.pages
    )
    values: list[Any] = []
    seen: set[str] = set()
    for page in pages:
        for block in page.blocks:
            slot_id = block.source_ids[0] if block.source_ids else None
            if not slot_id or slot_id in seen or slot_id not in slots:
                continue
            seen.add(slot_id)
            source = slots[slot_id]
            provenance = dict(source.provenance)
            if block.options.get("date_label"):
                provenance["date_label"] = block.options["date_label"]
            body = block.text
            caption = str(block.options.get("caption") or "").strip()
            if caption:
                body = f"{body}\n\n{caption}"
            if revision.recipe_id == "fact_card_set":
                source_count = len(block.options.get("source_refs") or [])
                evidence = (
                    f"\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u0438: {source_count}"
                    if revision.language.casefold().startswith("ru")
                    else f"Evidence: {source_count} source{'s' if source_count != 1 else ''}"
                )
                body = f"{body}\n\n{evidence}"
            values.append(
                replace(
                    source,
                    order=(
                        int(block.options["number"])
                        if revision.family == ProductFamily.CARD
                        and block.options.get("number") is not None
                        else source.order
                    ),
                    title=str(block.options.get("title") or source.title),
                    body=body,
                    answer=(
                        str(block.options["answer"])
                        if block.options.get("answer") is not None
                        else source.answer
                    ),
                    provenance=provenance,
                )
            )
    return values


def _section_name(mode: str, language: str) -> str:
    if language.casefold().startswith("ru"):
        return {
            "context": "\u041a\u041e\u041d\u0422\u0415\u041a\u0421\u0422",
            "people": "\u041b\u042e\u0414\u0418",
            "events": "\u0421\u041e\u0411\u042b\u0422\u0418\u042f",
            "timeline": "\u0425\u0420\u041e\u041d\u041e\u041b\u041e\u0413\u0418\u042f",
            "cause_effect": "\u041f\u0420\u0418\u0427\u0418\u041d\u042b \u0418 \u0421\u041b\u0415\u0414\u0421\u0422\u0412\u0418\u042f",
            "glossary": "\u0413\u041b\u041e\u0421\u0421\u0410\u0420\u0418\u0419",
            "visuals": "\u0418\u041b\u041b\u042e\u0421\u0422\u0420\u0410\u0426\u0418\u0418",
        }.get(mode, mode.replace("_", " ").upper())
    return mode.replace("_", " ").upper()


def _audience_name(audience: str, language: str) -> str:
    if language.casefold().startswith("ru"):
        return {
            "history_enthusiast": "\u043b\u044e\u0431\u0438\u0442\u0435\u043b\u0438 \u0438\u0441\u0442\u043e\u0440\u0438\u0438",
            "student": "\u0443\u0447\u0435\u043d\u0438\u043a\u0438",
            "teacher": "\u0443\u0447\u0438\u0442\u0435\u043b\u044f",
            "younger_audience": "\u043c\u043b\u0430\u0434\u0448\u0430\u044f \u0430\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f",
        }.get(audience, "\u043e\u0431\u0449\u0430\u044f")
    return audience.replace("_", " ").title()


def _validate_variant_profile(variant: ProductVariant | None, profile: str) -> None:
    if variant is None:
        return
    expected = "A4_PDF" if variant.page_size == "A4" else "US_LETTER_PDF"
    if profile != expected:
        raise ValidationError("preview profile does not match the selected variant page size")


def _draw_fitted_text(draw, text: str, box, font, fill: str, *, min_size: int) -> bool:
    x1, y1, x2, y2 = box
    max_width = max(1, x2 - x1)
    max_height = max(1, y2 - y1)
    selected = font
    lines = _wrap(draw, text, selected, max_width)
    while _text_height(selected, len(lines)) > max_height and selected.size > min_size:
        selected = _font(max(min_size, selected.size - 2), getattr(selected, "_repurpose_bold", False))
        lines = _wrap(draw, text, selected, max_width)
    overflow = _text_height(selected, len(lines)) > max_height
    visible: list[str] = []
    consumed = 0
    for line in lines:
        line_height = _line_height(selected)
        if consumed + line_height > max_height:
            break
        visible.append(line)
        consumed += line_height
    if overflow and visible:
        visible[-1] = _ellipsize(draw, visible[-1], selected, max_width)
    draw.multiline_text((x1, y1), "\n".join(visible), font=selected, fill=fill, spacing=max(4, selected.size // 5))
    return overflow


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    paragraphs = str(text).replace("\r", "").split("\n")
    lines: list[str] = []
    for paragraph in paragraphs:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if draw.textlength(candidate, font=font) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _ellipsize(draw, value: str, font, max_width: int) -> str:
    suffix = "..."
    candidate = value
    while candidate and draw.textlength(candidate + suffix, font=font) > max_width:
        candidate = candidate[:-1]
    return candidate.rstrip() + suffix


def _text_height(font, line_count: int) -> int:
    return max(1, line_count) * _line_height(font)


def _line_height(font) -> int:
    box = font.getbbox("Ag")
    return max(1, box[3] - box[1] + max(4, font.size // 5))


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    font = ImageFont.truetype(str(_font_path(bold)), size=size)
    font._repurpose_bold = bold
    return font


def _font_path(bold: bool) -> Path:
    candidates = (
        [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arialbd.ttf"]
        if bold
        else []
    ) + [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise RuntimeError("a Unicode TrueType font is required for Repurpose rendering")


def _write_pdf(
    path: Path,
    pages: list[RenderedPage],
    profile: str,
    *,
    revision: ProductRevision,
    composition: CompositionDocument,
) -> None:
    from fpdf import FPDF, TextMode

    page_format = "A4" if profile == "A4_PDF" else "Letter"
    pdf = FPDF(
        orientation=("L" if revision.design.orientation == "landscape" else "P"),
        unit="mm",
        format=page_format,
    )
    pdf.set_auto_page_break(False)
    pdf.set_creator("ToYouGen Repurpose Studio")
    pdf.set_producer(REPURPOSE_RENDERER_VERSION)
    pdf.set_title(path.stem)
    pdf.set_creation_date(datetime(2000, 1, 1, tzinfo=timezone.utc))
    pdf.add_font("RepurposeText", fname=str(_font_path(False)))
    for page_index, page in enumerate(pages):
        pdf.add_page()
        pdf.image(str(page.path), x=0, y=0, w=pdf.w, h=pdf.h)
        pdf.set_font("RepurposeText", size=7)
        pdf.text_mode = TextMode.INVISIBLE
        pdf.set_xy(4, 4)
        pdf.multi_cell(
            pdf.w - 8,
            3.2,
            _page_accessibility_text(revision, page_index, composition),
        )
    pdf.output(str(path))


def _page_accessibility_text(
    revision: ProductRevision,
    page_index: int,
    composition: CompositionDocument | None = None,
) -> str:
    enabled = (
        _composition_slots(revision, composition, page_index=page_index)
        if composition
        else [slot for slot in revision.content_slots if slot.enabled]
    )
    values = [revision.title]
    if revision.family == ProductFamily.CARD:
        slots = enabled if composition else enabled[page_index * 4 : page_index * 4 + 4]
        values.extend(
            f"{slot.title}\n{slot.body}"
            for slot in slots
        )
    elif revision.family == ProductFamily.POSTER:
        values.extend(
            f"{slot.provenance.get('date_label') or index + 1} - {slot.title}"
            for index, slot in enumerate(enabled)
        )
    elif revision.family == ProductFamily.DOCUMENT:
        if page_index == 0:
            values.append(revision.listing.short_summary)
        else:
            slot = enabled[0]
            values.extend((slot.title, slot.body))
    elif revision.family == ProductFamily.ACTIVITY:
        russian = revision.language.casefold().startswith("ru")
        mode = (
            str(composition.pages[page_index].options.get("mode") or "")
            if composition
            else ("answer_key" if page_index else "quiz")
        )
        values.append(
            ("\u041e\u0442\u0432\u0435\u0442\u044b" if russian else "Answer key")
            if mode == "answer_key"
            else ("\u0417\u0430\u0434\u0430\u043d\u0438\u0435" if russian else "Matching worksheet")
            if mode == "matching_worksheet"
            else ("\u0412\u043e\u043f\u0440\u043e\u0441\u044b" if russian else "Questions")
        )
        values.extend(
            f"{index}. {slot.answer if mode == 'answer_key' else slot.title}"
            for index, slot in enumerate(enabled, start=1)
        )
    if revision.design.footer:
        values.append(revision.design.footer)
    return "\n\n".join(str(value) for value in values if value)


def _png_bytes(image, *, dpi: int) -> bytes:
    from io import BytesIO

    stream = BytesIO()
    image.save(stream, format="PNG", dpi=(dpi, dpi), optimize=False, compress_level=6)
    return stream.getvalue()


def _resampling():
    from PIL import Image

    return Image.Resampling.LANCZOS


def _profile_pixels(profile: str, orientation: str) -> tuple[int, int]:
    width, height = PAGE_PIXELS[profile]
    return (height, width) if orientation == "landscape" else (width, height)


def _file_entry(path: Path, root: Path, profile: str, dpi: int) -> dict[str, Any]:
    from PIL import Image

    relative = path.relative_to(root).as_posix()
    entry: dict[str, Any] = {
        "path": relative,
        "profile": profile,
        "size_bytes": path.stat().st_size,
        "sha256": _sha256_file(path),
        "dpi": dpi,
    }
    if path.suffix.lower() == ".png":
        with Image.open(path) as image:
            entry.update({"width": image.width, "height": image.height})
    return entry


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"invalid render manifest: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError("invalid render manifest")
    return value


def _manifest_files_valid(root: Path, manifest: dict[str, Any]) -> bool:
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return False
    for item in files:
        if not isinstance(item, dict):
            return False
        relative = item.get("path")
        expected = item.get("sha256")
        if (
            not isinstance(relative, str)
            or not relative
            or ".." in Path(relative).parts
            or Path(relative).is_absolute()
            or not isinstance(expected, str)
        ):
            return False
        path = root / relative
        if not path.is_file() or _sha256_file(path) != expected:
            return False
    return True


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
