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


def test_documented_cli_examples_still_parse():
    import shlex

    from cli.parser import build_parser

    parser = build_parser()
    for path in (ROOT / "README.md", ROOT / "docs" / "CLI_REFERENCE.md"):
        commands = [
            line.removeprefix("python -m cli.main ")
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("python -m cli.main ")
        ]
        assert commands, path
        for command in commands:
            parser.parse_args(shlex.split(command))
