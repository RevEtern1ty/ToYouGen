"""Identify supported legacy commands and their replacements."""

from __future__ import annotations

from dataclasses import asdict, dataclass


LEGACY_REMOVAL_NOT_BEFORE = "2026-12-01"
LEGACY_REMOVAL_VERSION = "1.2.0"


@dataclass(frozen=True)
class DeprecationNotice:
    surface: str
    replacement: str
    removal_not_before: str = LEGACY_REMOVAL_NOT_BEFORE
    removal_version: str = LEGACY_REMOVAL_VERSION

    @property
    def message(self) -> str:
        return (
            f"DEPRECATED: {self.surface}; use {self.replacement}. Removal is "
            f"not before {self.removal_not_before} and version "
            f"{self.removal_version}."
        )

    def to_dict(self) -> dict[str, str]:
        return {**asdict(self), "message": self.message}


def legacy_media_notice(product: str) -> DeprecationNotice | None:
    if product not in {"video", "all"}:
        return None
    return DeprecationNotice(
        surface=f"legacy core.pipeline product={product}",
        replacement=(
            "the browser Audio, Visuals, Render, and Deliver stages or "
            "python -m cli.main production"
        ),
    )


def legacy_tk_notice() -> DeprecationNotice:
    return DeprecationNotice(
        surface="the Tk desktop UI",
        replacement="python -m ui.app",
    )
