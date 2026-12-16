"""Slice ordered records and report the bounds of a requested page."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from exceptions.validation import ValidationError


def paginate_records(
    records: Sequence[Mapping[str, Any]],
    *,
    id_field: str,
    limit: int = 100,
    cursor: str | None = None,
    maximum_limit: int = 100,
) -> dict[str, Any]:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= maximum_limit
    ):
        raise ValidationError(f"limit must be between 1 and {maximum_limit}")
    normalized = [dict(item) for item in records]
    identifiers: list[str] = []
    for item in normalized:
        identifier = item.get(id_field)
        if not isinstance(identifier, str) or not identifier:
            raise ValidationError(f"paginated records require {id_field}")
        identifiers.append(identifier)
    if len(set(identifiers)) != len(identifiers):
        raise ValidationError(f"paginated record {id_field} values must be unique")
    start = 0
    if cursor is not None:
        if not isinstance(cursor, str) or not cursor:
            raise ValidationError("cursor must be a non-empty string or null")
        try:
            start = identifiers.index(cursor) + 1
        except ValueError as exc:
            raise ValidationError("cursor is not in the current result") from exc
    selected = normalized[start : start + limit]
    has_more = start + len(selected) < len(normalized)
    next_cursor = (
        str(selected[-1][id_field]) if has_more and selected else None
    )
    return {
        "items": selected,
        "pagination": {
            "total": len(normalized),
            "returned": len(selected),
            "limit": limit,
            "cursor": cursor,
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
    }
