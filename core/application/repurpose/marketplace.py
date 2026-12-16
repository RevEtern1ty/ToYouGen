"""Resolve offline marketplace profiles and validate listing requirements."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from core.domain.repurpose import ListingDraft, MarketplaceProfile, get_marketplace_profile
from exceptions.validation import ValidationError


class MarketplaceAdapter(Protocol):
    profile: MarketplaceProfile

    def validate_listing(self, listing: ListingDraft) -> tuple[dict[str, Any], ...]: ...

    def validate_package(self, files: tuple[Path, ...]) -> tuple[dict[str, Any], ...]: ...

    def package_label(self) -> str: ...


@dataclass(frozen=True)
class LocalMarketplaceAdapter:
    profile: MarketplaceProfile

    def validate_listing(self, listing: ListingDraft) -> tuple[dict[str, Any], ...]:
        fields = listing.to_dict()
        issues: list[dict[str, Any]] = []
        for field in self.profile.required_listing_fields:
            if not fields.get(field):
                issues.append(
                    _issue("marketplace.listing.missing_field", "blocker", target=field)
                )
        if len(listing.title) > self.profile.max_title_length:
            issues.append(_issue("marketplace.listing.title_length", "blocker", target="title"))
        if len(listing.tags) > self.profile.max_tags:
            issues.append(_issue("marketplace.listing.tag_count", "blocker", target="tags"))
        for index, tag in enumerate(listing.tags):
            if len(tag) > self.profile.max_tag_length:
                issues.append(
                    _issue(
                        "marketplace.listing.tag_length",
                        "blocker",
                        target=f"tags.{index}",
                    )
                )
        return tuple(issues)

    def validate_package(self, files: tuple[Path, ...]) -> tuple[dict[str, Any], ...]:
        issues: list[dict[str, Any]] = []
        if len(files) > self.profile.max_files:
            issues.append(
                _issue(
                    "marketplace.package.file_count",
                    "blocker",
                    actual=len(files),
                    maximum=self.profile.max_files,
                )
            )
        for path in files:
            try:
                size = path.stat().st_size
            except OSError as exc:
                raise ValidationError(f"marketplace package file cannot be read: {path.name}") from exc
            if size > self.profile.max_file_size_bytes:
                issues.append(
                    _issue(
                        "marketplace.package.file_size",
                        "blocker",
                        target=path.name,
                        actual=size,
                        maximum=self.profile.max_file_size_bytes,
                    )
                )
        return tuple(issues)

    def package_label(self) -> str:
        return "Etsy_Package" if self.profile.marketplace == "etsy" else "Marketplace_Package"


def get_marketplace_adapter(
    marketplace: str,
    profile_version: str | None = None,
) -> LocalMarketplaceAdapter:
    return LocalMarketplaceAdapter(get_marketplace_profile(marketplace, profile_version))


def get_marketplace_adapter_by_version(profile_version: str) -> LocalMarketplaceAdapter:
    marketplace = "etsy" if profile_version.startswith("etsy-") else "generic"
    return get_marketplace_adapter(marketplace, profile_version)


def _issue(code: str, severity: str, **details: Any) -> dict[str, Any]:
    return {"code": code, "severity": severity, **details}
