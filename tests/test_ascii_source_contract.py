"""Enforce the repository character policy for Python source."""

from pathlib import Path


def test_python_sources_are_ascii_only():
    root = Path(__file__).parents[1]
    violations = []
    for folder in ("core", "cli", "ui", "tests"):
        for path in sorted((root / folder).rglob("*.py")):
            data = path.read_bytes()
            if any(byte > 0x7F for byte in data):
                violations.append(str(path.relative_to(root)))

    assert violations == []
