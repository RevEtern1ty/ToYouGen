"""Exercise storage and release operations under long Windows paths."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from scripts.qualify_long_paths import build_deep_path, run_case


def test_build_deep_path_meets_requested_absolute_length(tmp_path: Path) -> None:
    target = len(str(tmp_path.resolve())) + 140
    deep = build_deep_path(tmp_path / "case", target)
    assert len(str(deep)) == target
    assert max(len(part) for part in deep.parts) <= 48


@pytest.mark.skipif(os.name != "nt", reason="Windows long-path qualification")
def test_atomic_storage_at_260_character_root(tmp_path: Path) -> None:
    result = run_case(tmp_path / "matrix", 260)
    assert result["status"] == "passed"
    assert result["deep_root_length"] == 260
