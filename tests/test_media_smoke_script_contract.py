from pathlib import Path


def test_media_smoke_script_uses_mock_all_product_contract():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "smoke-media.ps1").read_text(
        encoding="utf-8"
    )

    assert '@("delete", "topic", $Topic, "--yes")' in script
    assert '"--product", "all"' in script
    assert '"--fail-fast"' in script
    assert '"audio.mp3"' in script
    assert '"audio.json"' in script
    assert '"images\\image.json"' in script
    assert '"video.mp4"' in script
    assert '"video.json"' in script
    assert '"shorts\\shorts.json"' in script
    assert '"metadata.json"' in script
    assert '"script.md"' in script
    assert '"script.pdf"' in script
    assert '"script.pdf.json"' in script
    assert "$data.schema_version -eq 1" in script
