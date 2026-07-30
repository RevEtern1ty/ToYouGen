from pathlib import Path


def test_bootstrap_script_creates_venv_installs_requirements_and_runs_doctor():
    repository_root = Path(__file__).resolve().parents[1]
    script = (repository_root / "scripts" / "bootstrap.ps1").read_text(
        encoding="utf-8"
    )

    assert "[switch]$RecreateVenv" in script
    assert "[switch]$SkipInstall" in script
    assert '"Scripts\\python.exe"' in script
    assert '@("-m", "venv", ".venv")' in script
    assert "-m pip install -r requirements.txt" in script
    assert "-m cli.main doctor" in script
    assert "Refusing to remove virtualenv outside repository" in script
