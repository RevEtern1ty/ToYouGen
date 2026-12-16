"""Check record ordering, page bounds and pagination metadata."""

import pytest

from core.application.pagination import paginate_records
from exceptions.validation import ValidationError


def test_large_history_is_bounded_and_cursor_paginated() -> None:
    records = [
        {"revision_id": f"revision_{index:04d}"}
        for index in range(1000)
    ]

    first = paginate_records(records, id_field="revision_id")
    second = paginate_records(
        records,
        id_field="revision_id",
        cursor=first["pagination"]["next_cursor"],
    )

    assert len(first["items"]) == 100
    assert first["pagination"] == {
        "total": 1000,
        "returned": 100,
        "limit": 100,
        "cursor": None,
        "next_cursor": "revision_0099",
        "has_more": True,
    }
    assert second["items"][0]["revision_id"] == "revision_0100"


def test_large_asset_page_honors_limit_and_rejects_stale_cursor() -> None:
    assets = [
        {"asset_id": f"asset_{index:03d}"}
        for index in range(500)
    ]

    page = paginate_records(assets, id_field="asset_id", limit=25)

    assert len(page["items"]) == 25
    assert page["pagination"]["next_cursor"] == "asset_024"
    with pytest.raises(ValidationError, match="current result"):
        paginate_records(
            assets,
            id_field="asset_id",
            cursor="asset_missing",
        )
    with pytest.raises(ValidationError, match="between 1 and 100"):
        paginate_records(assets, id_field="asset_id", limit=101)
