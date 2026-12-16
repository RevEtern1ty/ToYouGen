"""Check that documented commands and output names match the application."""

from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_readme_documents_sidecar_artifacts():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    for name in (
        "script.pdf.json",
        "audio.json",
        "images/image.json",
        "video.json",
        "shorts/shorts.json",
        "metadata.json",
    ):
        assert name in readme


def test_ui_readme_uses_explicit_delete_contract():
    readme = (ROOT / "ui" / "README.md").read_text(encoding="utf-8")

    assert "python -m cli.main delete topic <topic> --yes" in readme
    assert "python -m cli.main delete <topic>" not in readme
