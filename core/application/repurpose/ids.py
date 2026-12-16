"""Generate and check identifiers for knowledge and product records."""

from __future__ import annotations

from uuid import uuid4


def new_repurpose_id(prefix: str) -> str:
    """Return a compact storage-safe ID for deeply nested Windows paths."""

    return f"{prefix}_{uuid4().hex[:16]}"
