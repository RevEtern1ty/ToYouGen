"""Check the commands and safeguards used by the smoke script."""

from pathlib import Path


def test_smoke_script_uses_current_text_mvp_cli_contract():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "smoke.ps1").read_text(
        encoding="utf-8"
    )

    assert '@("delete", "topic", $Topic, "--yes")' in script
    assert script.count('"--product", "text"') == 3
    assert '@("clean", $Topic, "--step", "fact_check_script")' in script
    assert '"claims.json"' in script
    assert '"script_fact_report.json"' in script
    assert '"pipeline_result.json"' in script
    assert "generate_metadata" not in script
    assert "metadata.json" not in script
