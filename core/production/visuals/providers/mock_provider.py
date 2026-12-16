"""Produce deterministic images without contacting a remote service."""

from __future__ import annotations

import hashlib
import io
import textwrap

from PIL import Image, ImageDraw

from core.domain.visuals import VisualPromptRevision
from core.production.visuals.providers.base import VisualProviderResponse


class MockVisualProvider:
    """Create deterministic, valid local PNGs without network access."""

    def generate(
        self,
        prompt: VisualPromptRevision,
        *,
        seed: int | None = None,
    ) -> VisualProviderResponse:
        actual_seed = seed if seed is not None else _prompt_seed(prompt)
        digest = hashlib.sha256(
            f"{actual_seed}:{prompt.description}".encode("utf-8")
        ).digest()
        background = tuple(28 + byte % 92 for byte in digest[:3])
        accent = tuple(128 + byte % 112 for byte in digest[3:6])
        canvas = Image.new("RGB", (1280, 720), background)
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((52, 52, 1228, 668), outline=accent, width=5)
        draw.rectangle((84, 96, 1196, 176), fill=(18, 20, 26))
        draw.text((112, 122), f"SCENE {prompt.scene_id}", fill=accent)
        body = "\n".join(textwrap.wrap(prompt.description, width=54)[:6])
        draw.multiline_text((112, 238), body, fill=(244, 246, 250), spacing=14)
        draw.text(
            (112, 610),
            f"{prompt.style or 'documentary'} / seed {actual_seed}",
            fill=(210, 216, 226),
        )
        stream = io.BytesIO()
        canvas.save(stream, format="PNG", optimize=True)
        return VisualProviderResponse(
            content=stream.getvalue(),
            filename=f"{prompt.scene_id}-{actual_seed}.png",
            provider="mock",
            model="mock-visual-v1",
            seed=actual_seed,
        )


def _prompt_seed(prompt: VisualPromptRevision) -> int:
    digest = hashlib.sha256(
        f"{prompt.scene_id}:{prompt.description}".encode("utf-8")
    ).digest()
    return int.from_bytes(digest[:4], "big")
