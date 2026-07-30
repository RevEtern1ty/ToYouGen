from pathlib import Path


def test_start_ui_script_bootstraps_environment_and_runs_ui_app():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "start-ui.ps1").read_text(
        encoding="utf-8"
    )

    assert '[string]$BindHost = "127.0.0.1"' in script
    assert "[int]$Port = 8765" in script
    assert "[switch]$SkipBootstrap" in script
    assert "[switch]$RefreshDependencies" in script
    assert "[switch]$OpenBrowser" in script
    assert '"scripts\\bootstrap.ps1"' in script
    assert '".venv\\Scripts\\python.exe"' in script
    assert '"Virtual environment Python is missing. Run scripts/bootstrap.ps1 first."' in script
    assert "Start-Process $Url" in script
    assert "-m ui.app --host $BindHost --port $Port" in script


def test_start_ui_script_skips_dependency_install_when_venv_exists():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "start-ui.ps1").read_text(
        encoding="utf-8"
    )

    assert "(Test-Path -LiteralPath $VenvPython) -and -not $RefreshDependencies" in script
    assert '$bootstrapArgs += "-SkipInstall"' in script
