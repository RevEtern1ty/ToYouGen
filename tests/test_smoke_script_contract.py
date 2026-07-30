from pathlib import Path


def test_smoke_script_uses_current_text_mvp_cli_contract():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "smoke.ps1").read_text(
        encoding="utf-8"
    )

    assert '@("delete", "topic", $Topic, "--yes")' in script
    assert script.count('"--product", "text"') == 7
    assert script.count('"--product", "video"') == 1
    assert '@("prompt", "history", $Topic, "outline", "--json")' in script
    assert '@("prompt", "restore", $Topic, "outline", $promptRevision[0].revision_id)' in script
    assert '@("export", "package", $Topic, "--profile", "text", "--dir", "output/.smoke_exports/$Topic", "--yes")' in script
    assert '@("export", "package", $Topic, "--profile", "youtube", "--dir", "output/.smoke_exports/$Topic-youtube", "--yes")' in script
    assert '"export_manifest.json"' in script
    assert '"PUBLISH_CHECKLIST.md"' in script
    assert '"subtitles.srt"' in script
    assert '@("clean", $Topic, "--step", "fact_check_script")' in script
    assert '@("topic", "backup", $Topic, "--dir", "output/.smoke_backups", "--include-output")' in script
    assert "$Topic-*.toyougen-topic.zip" in script
    assert '@("artifact", "history", $Topic, "script_path", "--json")' in script
    assert '@("artifact", "restore", $Topic, "script_path", $draftRevision[0].revision_id, "--to", "draft")' in script
    assert '"claims.json"' in script
    assert '"script_fact_report.json"' in script
    assert '"pipeline_result.json"' in script
    assert '"metadata.json"' in script
