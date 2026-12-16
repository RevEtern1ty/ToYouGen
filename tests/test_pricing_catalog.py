"""Verify provider pricing and estimates for known and unknown models."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from core.domain.pricing import (
    DEFAULT_PRICING_PATH,
    PriceStatus,
    PricingCatalog,
)
from exceptions.validation import ValidationError


def _catalog(on: date) -> PricingCatalog:
    return PricingCatalog.from_path(DEFAULT_PRICING_PATH, today=lambda: on)


def test_current_openai_estimate_has_versioned_provenance() -> None:
    estimate = _catalog(date(2026, 12, 16)).estimate(
        "openai",
        "gpt-5.6-sol",
        {
            "input_tokens": 80,
            "cached_input_tokens": 20,
            "output_tokens": 50,
        },
    )
    payload = estimate.to_dict()

    assert estimate.status is PriceStatus.CURRENT
    assert estimate.amount_usd == 0.00191
    assert payload["catalog_version"] == "2026-12-16.1"
    assert payload["acknowledgement_required"] is False
    assert {item["unit"] for item in payload["provenance"]} == {
        "input_tokens",
        "cached_input_tokens",
        "output_tokens",
    }
    assert all(
        item["last_verified_on"] == "2026-12-16"
        for item in payload["provenance"]
    )
    assert all(
        item["source_url"].startswith("https://")
        for item in payload["provenance"]
    )


def test_expired_and_unknown_prices_never_return_false_amount() -> None:
    expired = _catalog(date(2027, 1, 16)).estimate(
        "openai",
        "gpt-5.6-sol",
        {"input_tokens": 100},
    )
    unknown = _catalog(date(2026, 12, 16)).estimate(
        "openai",
        "gpt-5.6",
        {"input_tokens": 100},
    )

    assert expired.status is PriceStatus.EXPIRED
    assert expired.amount_usd is None
    assert expired.to_dict()["acknowledgement_required"] is True
    assert unknown.status is PriceStatus.UNKNOWN
    assert unknown.amount_usd is None


@pytest.mark.parametrize(
    ("model", "characters", "expected"),
    [
        ("eleven_multilingual_v2", 1000, 0.08),
        ("eleven_flash_v2_5", 1000, 0.04),
        ("eleven_turbo_v2_5", 2500, 0.10),
    ],
)
def test_elevenlabs_character_estimates(
    model: str,
    characters: int,
    expected: float,
) -> None:
    estimate = _catalog(date(2026, 12, 16)).estimate(
        "elevenlabs",
        model,
        {"characters": characters},
    )

    assert estimate.status is PriceStatus.CURRENT
    assert estimate.amount_usd == expected
    assert estimate.to_dict()["currency"] == "USD"


def test_catalog_rejects_unsupported_schema(tmp_path: Path) -> None:
    path = tmp_path / "pricing.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "catalog_version": "future",
                "entries": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="schema is unsupported"):
        PricingCatalog.from_path(path)


def test_catalog_rejects_invalid_quantity() -> None:
    with pytest.raises(ValidationError, match="quantities"):
        _catalog(date(2026, 12, 16)).estimate(
            "openai",
            "gpt-5.6-sol",
            {"input_tokens": -1},
        )


def test_each_rate_expires_after_its_validity_window() -> None:
    for entry in _catalog(date(2026, 12, 16)).entries:
        # Keep the check deterministic when the live wall clock crosses expiry.
        args = entry.provider, entry.model, {entry.unit: entry.unit_size}
        current = _catalog(entry.expires_on).estimate(*args)
        expired = _catalog(entry.expires_on + timedelta(days=1)).estimate(*args)

        assert current.status is PriceStatus.CURRENT
        assert current.amount_usd == float(entry.price)
        assert expired.status is PriceStatus.EXPIRED
        assert expired.amount_usd is None
        assert expired.to_dict()["acknowledgement_required"] is True
