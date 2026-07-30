from pathlib import Path


def test_release_runbook_covers_install_start_smoke_and_recovery():
    repository_root = Path(__file__).resolve().parents[1]
    runbook = (repository_root / "docs" / "RELEASE_RUNBOOK.md").read_text(
        encoding="utf-8"
    )

    assert "scripts/bootstrap.ps1" in runbook
    assert "scripts/start-ui.ps1" in runbook
    assert "python -m ui.app --host <host> --port" in runbook
    assert "pytest -p no:cacheprovider" in runbook
    assert "scripts/smoke.ps1" in runbook
    assert "scripts/smoke-media.ps1" in runbook
    assert "git ls-files data output topics.yaml" in runbook
    assert "cli.main inspect <topic>" in runbook
    assert "cli.main health <topic>" in runbook
    assert "cli.main status <topic>" in runbook
    assert "## Backup" in runbook
    assert "## Recovery" in runbook
    assert "Copy-Item -LiteralPath backup-<stamp>\\output\\<topic>" in runbook


def test_readme_points_to_release_runbook_and_ui_start_script():
    repository_root = Path(__file__).resolve().parents[1]
    readme = (repository_root / "README.md").read_text(encoding="utf-8")

    assert "scripts/start-ui.ps1" in readme
    assert "scripts/smoke-media.ps1" in readme
    assert "docs/RELEASE_RUNBOOK.md" in readme
