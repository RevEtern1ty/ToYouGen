from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from core.application.repurpose.product_service import ProductService
from core.application.visuals.visual_store import VisualStore
from core.domain.repurpose import (
    DESIGN_TEMPLATES,
    ProductFamily,
    ProductRevision,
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

    def render_preview(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        profile: str = "A4_PDF",
        page: int = 1,
    ) -> dict[str, Any]:
        if profile not in PAGE_PIXELS:
            raise ValidationError("preview profile must be A4_PDF or US_LETTER_PDF")
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        if revision.family == ProductFamily.BUNDLE:
            raise ValidationError("bundles do not have rendered page previews")
        page_count = self._page_count(revision)
        if isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= page_count:
            raise ValidationError(f"preview page must be between 1 and {page_count}")
        width, height = _profile_pixels(profile, revision.design.orientation)
        image, overflow = self._render_page(revision, page - 1, width, height)
        preview_width = 960
        preview_height = round(height * preview_width / width)
        preview = image.resize((preview_width, preview_height), _resampling())
        path = self.store.preview_path(
            topic_id, product_id, revision.revision_id, profile, page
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
            "cache_path": path,
        }

    def render_full(
        self,
        topic_id: str,
        product_id: str,
        *,
        revision_id: str | None = None,
        profiles: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        product = self.products.get_product(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(product["revision"])
        if revision.family == ProductFamily.BUNDLE:
            raise ValidationError("bundle rendering is performed during export")
        requested = tuple(dict.fromkeys(profiles or revision.output_profiles))
        supported = {"A4_PDF", "US_LETTER_PDF", "INDIVIDUAL_PNG", "PREVIEW_PNG"}
        unknown = sorted(set(requested) - supported)
        if unknown:
            raise ValidationError(f"unsupported render profiles: {', '.join(unknown)}")
        render_key = hashlib.sha256(
            json.dumps(
                {
                    "revision_sha256": revision.revision_sha256,
                    "profiles": requested,
                    "renderer": REPURPOSE_RENDERER_VERSION,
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
                    pages = self._write_pages(revision, page_dir, width, height)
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
                    for index, slot in enumerate(
                        (item for item in revision.content_slots if item.enabled), start=1
                    ):
                        image, overflow = self._render_card(revision, slot, *CARD_PIXELS)
                        output = card_dir / f"card-{index:03d}.png"
                        output.write_bytes(_png_bytes(image, dpi=PRINT_DPI))
                        files.append(
                            _file_entry(output, staging, profile, PRINT_DPI)
                        )
                        if overflow:
                            overflow_pages.append(f"{profile}:{index}")
                elif profile == "PREVIEW_PNG":
                    width, height = _profile_pixels(
                        "A4_PDF", revision.design.orientation
                    )
                    image, overflow = self._render_page(revision, 0, width, height)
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
    ) -> list[RenderedPage]:
        directory.mkdir(parents=True, exist_ok=True)
        count = self._page_count(revision)
        pages: list[RenderedPage] = []
        for index in range(count):
            image, overflow = self._render_page(revision, index, width, height)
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
    ):
        from PIL import Image, ImageDraw

        template = get_design_template(revision.design.template_id)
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
        density_font = {"airy": 1.04, "comfortable": 1.0, "compact": 0.9}[
            revision.design.text_density
        ]
        spacing_scale = float(template.tokens.get("spacing_scale", 1.0)) * {
            "airy": 1.16,
            "comfortable": 1.0,
            "compact": 0.84,
        }[revision.design.text_density]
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
        enabled = [slot for slot in revision.content_slots if slot.enabled]

        if revision.family == ProductFamily.CARD:
            page_slots = enabled[page_index * 4 : page_index * 4 + 4]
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
        elif revision.family == ProductFamily.POSTER:
            count = max(1, len(enabled))
            row_height = (content_bottom - content_top) // count
            for index, slot in enumerate(enabled):
                y = content_top + index * row_height
                draw.line(
                    (margin + 125, y + 20, margin + 125, y + row_height),
                    fill=colors["accent"],
                    width=12,
                )
                label = slot.provenance.get("date_label") or str(index + 1)
                draw.text((margin + 160, y + 20), str(label), font=small_font, fill=colors["accent"])
                overflow = _draw_fitted_text(
                    draw,
                    slot.title,
                    (margin + 480, y + 15, width - margin - 90, y + row_height - 5),
                    title_font,
                    colors["text"],
                    min_size=22,
                ) or overflow
        elif revision.family == ProductFamily.DOCUMENT:
            if page_index == 0:
                subtitle = revision.listing.short_summary
                overflow = _draw_fitted_text(
                    draw,
                    subtitle,
                    (margin + 100, content_top + 120, width - margin - 100, content_bottom - 120),
                    title_font,
                    colors["muted_text"],
                    min_size=28,
                )
            else:
                slot = enabled[page_index - 1]
                overflow = _draw_fitted_text(
                    draw,
                    slot.title,
                    (margin + 100, content_top, width - margin - 100, content_top + 260),
                    title_font,
                    colors["accent"],
                    min_size=26,
                )
                overflow = _draw_fitted_text(
                    draw,
                    slot.body,
                    (margin + 100, content_top + 300, width - margin - 100, content_bottom),
                    body_font,
                    colors["text"],
                    min_size=22,
                ) or overflow
        elif revision.family == ProductFamily.ACTIVITY:
            russian = revision.language.casefold().startswith("ru")
            heading = (
                ("\u041e\u0442\u0432\u0435\u0442\u044b" if russian else "Answer key")
                if page_index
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
            for index, slot in enumerate(enabled, start=1):
                value = slot.answer if page_index else slot.title
                if page_index and not value:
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

    def _render_card(self, revision: ProductRevision, slot, width: int, height: int):
        from PIL import Image, ImageDraw

        template = get_design_template(revision.design.template_id)
        colors = _colors(template.tokens)
        image = Image.new("RGB", (width, height), colors["background"])
        draw = ImageDraw.Draw(image)
        overflow = self._draw_slot(
            draw, revision, slot, (55, 55, width - 55, height - 55), colors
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
            _page_accessibility_text(revision, page_index),
        )
    pdf.output(str(path))


def _page_accessibility_text(
    revision: ProductRevision,
    page_index: int,
) -> str:
    enabled = [slot for slot in revision.content_slots if slot.enabled]
    values = [revision.title]
    if revision.family == ProductFamily.CARD:
        slots = enabled[page_index * 4 : page_index * 4 + 4]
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
            slot = enabled[page_index - 1]
            values.extend((slot.title, slot.body))
    elif revision.family == ProductFamily.ACTIVITY:
        russian = revision.language.casefold().startswith("ru")
        values.append(
            ("\u041e\u0442\u0432\u0435\u0442\u044b" if russian else "Answer key")
            if page_index
            else ("\u0412\u043e\u043f\u0440\u043e\u0441\u044b" if russian else "Questions")
        )
        values.extend(
            f"{index}. {slot.answer if page_index else slot.title}"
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
