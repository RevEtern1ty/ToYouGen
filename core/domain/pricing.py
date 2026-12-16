"""Represent provider prices and estimated usage costs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Mapping

from exceptions.validation import ValidationError


PRICING_SCHEMA_VERSION = 1
DEFAULT_PRICING_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "provider_pricing.v1.json"
)


class PriceStatus(str, Enum):
    CURRENT = "CURRENT"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class PricingEntry:
    provider: str
    model: str
    unit: str
    currency: str
    price: Decimal
    unit_size: int
    effective_on: date
    last_verified_on: date
    expires_on: date
    source_url: str

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PricingEntry":
        required = {
            "provider",
            "model",
            "unit",
            "currency",
            "price",
            "unit_size",
            "effective_on",
            "last_verified_on",
            "expires_on",
            "source_url",
        }
        if set(value) != required:
            raise ValidationError("pricing entry fields are invalid")
        try:
            price = Decimal(str(value["price"]))
            effective = date.fromisoformat(str(value["effective_on"]))
            verified = date.fromisoformat(str(value["last_verified_on"]))
            expires = date.fromisoformat(str(value["expires_on"]))
        except (InvalidOperation, ValueError) as exc:
            raise ValidationError("pricing entry dates or price are invalid") from exc
        unit_size = value["unit_size"]
        if isinstance(unit_size, bool) or not isinstance(unit_size, int) or unit_size <= 0:
            raise ValidationError("pricing unit_size must be a positive integer")
        text_values = {
            field: value[field]
            for field in ("provider", "model", "unit", "currency", "source_url")
        }
        if not all(isinstance(item, str) and item.strip() for item in text_values.values()):
            raise ValidationError("pricing text fields must be non-empty strings")
        if price < 0 or verified < effective or expires < verified:
            raise ValidationError("pricing entry chronology or price is invalid")
        if value["currency"] != "USD":
            raise ValidationError("pricing catalog currency must be USD")
        if not str(value["source_url"]).startswith("https://"):
            raise ValidationError("pricing source_url must use https")
        return cls(
            provider=str(value["provider"]).strip().casefold(),
            model=str(value["model"]).strip().casefold(),
            unit=str(value["unit"]).strip(),
            currency="USD",
            price=price,
            unit_size=unit_size,
            effective_on=effective,
            last_verified_on=verified,
            expires_on=expires,
            source_url=str(value["source_url"]).strip(),
        )


@dataclass(frozen=True)
class PriceEstimate:
    status: PriceStatus
    provider: str
    model: str
    catalog_version: str
    amount_usd: float | None
    quantities: Mapping[str, int]
    provenance: tuple[Mapping[str, Any], ...]
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "provider": self.provider,
            "model": self.model,
            "catalog_version": self.catalog_version,
            "amount_usd": self.amount_usd,
            "currency": "USD",
            "quantities": dict(self.quantities),
            "provenance": [dict(item) for item in self.provenance],
            "acknowledgement_required": self.status is not PriceStatus.CURRENT,
            "reason": self.reason,
        }


class PricingCatalog:
    def __init__(
        self,
        *,
        catalog_version: str,
        entries: tuple[PricingEntry, ...],
        today: Callable[[], date] | None = None,
    ) -> None:
        if not catalog_version.strip():
            raise ValidationError("pricing catalog_version is required")
        self.catalog_version = catalog_version
        self.entries = entries
        self._today = today or date.today
        keys = [(item.provider, item.model, item.unit) for item in entries]
        if len(keys) != len(set(keys)):
            raise ValidationError("pricing catalog contains duplicate entries")

    @classmethod
    def from_path(
        cls,
        path: Path,
        *,
        today: Callable[[], date] | None = None,
    ) -> "PricingCatalog":
        try:
            value = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid pricing catalog: {exc}") from exc
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValidationError("pricing catalog schema is unsupported")
        if set(value) != {"schema_version", "catalog_version", "entries"}:
            raise ValidationError("pricing catalog fields are invalid")
        raw_entries = value.get("entries")
        if not isinstance(raw_entries, list):
            raise ValidationError("pricing catalog entries must be a list")
        if not all(isinstance(item, Mapping) for item in raw_entries):
            raise ValidationError("pricing catalog entries must be objects")
        return cls(
            catalog_version=str(value.get("catalog_version") or ""),
            entries=tuple(
                PricingEntry.from_dict(item)
                for item in raw_entries
            ),
            today=today,
        )

    def estimate(
        self,
        provider: str,
        model: str,
        quantities: Mapping[str, int],
    ) -> PriceEstimate:
        normalized = _quantities(quantities)
        provider_key = provider.strip().casefold()
        model_key = model.strip().casefold()
        matching = {
            item.unit: item
            for item in self.entries
            if item.provider == provider_key and item.model == model_key
        }
        required_units = {unit for unit, quantity in normalized.items() if quantity > 0}
        missing = sorted(required_units - set(matching))
        if missing or not matching:
            return PriceEstimate(
                status=PriceStatus.UNKNOWN,
                provider=provider_key,
                model=model_key,
                catalog_version=self.catalog_version,
                amount_usd=None,
                quantities=normalized,
                provenance=(),
                reason=(
                    "No current catalog entry for units: " + ", ".join(missing)
                    if missing
                    else "Provider/model is absent from the pricing catalog."
                ),
            )
        today = self._today()
        used = [matching[unit] for unit in sorted(required_units)] or list(matching.values())
        if any(today < item.effective_on for item in used):
            return self._non_current(
                PriceStatus.UNKNOWN,
                provider_key,
                model_key,
                normalized,
                used,
                "Pricing entries are not effective yet.",
            )
        if any(today > item.expires_on for item in used):
            return self._non_current(
                PriceStatus.EXPIRED,
                provider_key,
                model_key,
                normalized,
                used,
                "Pricing verification has expired; refresh the catalog.",
            )
        total = sum(
            Decimal(normalized[unit]) * matching[unit].price
            / Decimal(matching[unit].unit_size)
            for unit in required_units
        )
        return PriceEstimate(
            status=PriceStatus.CURRENT,
            provider=provider_key,
            model=model_key,
            catalog_version=self.catalog_version,
            amount_usd=round(float(total), 8),
            quantities=normalized,
            provenance=_provenance(used),
        )

    def _non_current(
        self,
        status: PriceStatus,
        provider: str,
        model: str,
        quantities: Mapping[str, int],
        used: list[PricingEntry],
        reason: str,
    ) -> PriceEstimate:
        return PriceEstimate(
            status=status,
            provider=provider,
            model=model,
            catalog_version=self.catalog_version,
            amount_usd=None,
            quantities=quantities,
            provenance=_provenance(used),
            reason=reason,
        )


@lru_cache(maxsize=1)
def default_pricing_catalog() -> PricingCatalog:
    return PricingCatalog.from_path(DEFAULT_PRICING_PATH)


def _quantities(values: Mapping[str, int]) -> dict[str, int]:
    result: dict[str, int] = {}
    for unit, quantity in values.items():
        if (
            not isinstance(unit, str)
            or not unit
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or quantity < 0
        ):
            raise ValidationError("pricing quantities are invalid")
        result[unit] = quantity
    return result


def _provenance(entries: list[PricingEntry]) -> tuple[Mapping[str, Any], ...]:
    return tuple(
        {
            "unit": item.unit,
            "price": str(item.price),
            "unit_size": item.unit_size,
            "effective_on": item.effective_on.isoformat(),
            "last_verified_on": item.last_verified_on.isoformat(),
            "expires_on": item.expires_on.isoformat(),
            "source_url": item.source_url,
        }
        for item in sorted(entries, key=lambda entry: entry.unit)
    )
