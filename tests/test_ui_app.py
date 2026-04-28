from types import SimpleNamespace

from ui.app import run_pipeline_command


def test_ui_rejects_prod_mode(monkeypatch):
    calls = []
    monkeypatch.setattr("ui.app.subprocess.run", lambda *args, **kwargs: calls.append(args))

    result = run_pipeline_command("test", "prod")

    assert not result["success"]
    assert "dry-run and mock" in result["output"]
    assert calls == []


def test_ui_dry_run_uses_existing_cli_command(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("ui.app.subprocess.run", fake_run)

    result = run_pipeline_command("test", "dry-run")

    assert result["success"]
    assert captured["command"][-5:] == ["-m", "cli.main", "run", "test", "--dry-run"]
    assert captured["kwargs"]["env"]["PYTHONIOENCODING"] == "utf-8"
