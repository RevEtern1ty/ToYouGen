"""Check environment diagnostics for missing or incompatible dependencies."""

import hashlib
from importlib.metadata import PackageNotFoundError
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import cli.commands.doctor_commands as doctor_commands
import cli.main as cli_main
from core.service.environment_service import build_environment_report, matches_release_lock


HEALTHY_DISTRIBUTIONS = {
    "PyYAML": "6.0.3",
    "pytest": "9.1.1",
    "fpdf2": "2.8.8",
    "Pillow": "13.0.0",
    "fpdf": None,
}


def _write_lock(root: Path, contents: bytes) -> None:
    (root / "requirements-lock.txt").write_bytes(contents)
    (root / "requirements-lock.sha256").write_text(
        f"{hashlib.sha256(contents).hexdigest()}  requirements-lock.txt\n", encoding="ascii"
    )


def test_offline_start_requires_matching_versions_and_an_intact_lock(tmp_path, monkeypatch):
    installed = {"PyYAML": "6.0.5", "Pillow": "13.0.0"}
    monkeypatch.setattr("core.service.environment_service.version", installed.get)
    assert not matches_release_lock(tmp_path)
    _write_lock(tmp_path, b"PyYAML==6.0.5\nPillow==13.0.0\n")
    assert matches_release_lock(tmp_path)

    installed["Pillow"] = "12.0.0"
    assert not matches_release_lock(tmp_path)
    # Even a modified lock that matches the installed versions must be rejected.
    (tmp_path / "requirements-lock.txt").write_bytes(b"PyYAML==6.0.5\nPillow==12.0.0\n")
    assert not matches_release_lock(tmp_path)


def test_missing_package_requires_installation(tmp_path, monkeypatch):
    def missing(name):
        raise PackageNotFoundError(name)

    monkeypatch.setattr("core.service.environment_service.version", missing)
    _write_lock(tmp_path, b"Pillow==13.0.0\n")
    assert not matches_release_lock(tmp_path)


@pytest.mark.parametrize("contents", [b"", b"PyYAML>=6\n", b"unreadable\xff\n"])
def test_offline_start_rejects_unverifiable_locks(tmp_path, contents):
    _write_lock(tmp_path, contents)
    assert not matches_release_lock(tmp_path)


def test_environment_report_accepts_clean_supported_environment():
    report = build_environment_report(
        python_version=(3, 13, 5),
        installed_versions=HEALTHY_DISTRIBUTIONS,
        in_virtualenv=True,
        executable="python",
    )

    assert report["ok"] is True
    assert all(check["status"] == "ok" for check in report["checks"])


def test_environment_report_detects_pdf_conflict_and_missing_dependency():
    distributions = dict(HEALTHY_DISTRIBUTIONS)
    distributions["fpdf"] = "1.7.2"
    distributions["Pillow"] = None

    report = build_environment_report(
        python_version=(3, 13, 5),
        installed_versions=distributions,
        in_virtualenv=True,
    )

    errors = {
        check["name"]: check["message"]
        for check in report["checks"]
        if check["status"] == "error"
    }
    assert report["ok"] is False
    assert errors["Pillow"] == "Pillow is not installed"
    assert "conflicts with fpdf2" in errors["pdf_namespace"]
    pdf_check = next(
        check for check in report["checks"] if check["name"] == "pdf_namespace"
    )
    assert "pip uninstall fpdf" in pdf_check["remediation"]


def test_environment_report_warns_outside_venv_without_failing():
    report = build_environment_report(
        python_version=(3, 11, 0),
        installed_versions=HEALTHY_DISTRIBUTIONS,
        in_virtualenv=False,
    )

    assert report["ok"] is True
    virtualenv_check = next(
        check for check in report["checks"] if check["name"] == "virtualenv"
    )
    assert virtualenv_check["status"] == "warning"


def test_doctor_command_returns_nonzero_for_environment_errors(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor_commands,
        "build_environment_report",
        lambda: {
            "ok": False,
            "python_executable": "python",
            "checks": [
                {"name": "Pillow", "status": "error", "message": "missing"}
            ],
        },
    )

    assert doctor_commands.handle_doctor(SimpleNamespace()) == 2
    assert "[ERROR] Pillow: missing" in capsys.readouterr().out


def test_doctor_command_prints_remediation(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor_commands,
        "build_environment_report",
        lambda: {
            "ok": False,
            "python_executable": "python",
            "checks": [
                {
                    "name": "pdf_namespace",
                    "status": "error",
                    "message": "legacy fpdf conflicts with fpdf2",
                    "remediation": "python -m pip uninstall fpdf",
                }
            ],
        },
    )

    assert doctor_commands.handle_doctor(SimpleNamespace()) == 2
    output = capsys.readouterr().out
    assert "[ERROR] pdf_namespace: legacy fpdf conflicts with fpdf2" in output
    assert "fix: python -m pip uninstall fpdf" in output


def test_doctor_json_output_is_machine_readable(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor_commands,
        "build_environment_report",
        lambda: {
            "ok": True,
            "python_executable": "python",
            "checks": [
                {
                    "name": "virtualenv",
                    "status": "warning",
                    "message": "not active",
                }
            ],
        },
    )

    code = doctor_commands.handle_doctor(
        SimpleNamespace(json=True, strict=False)
    )

    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["strict_ok"] is False


def test_doctor_strict_fails_on_warnings(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor_commands,
        "build_environment_report",
        lambda: {
            "ok": True,
            "python_executable": "python",
            "checks": [
                {
                    "name": "virtualenv",
                    "status": "warning",
                    "message": "not active",
                }
            ],
        },
    )

    code = doctor_commands.handle_doctor(
        SimpleNamespace(json=True, strict=True)
    )

    assert code == 2
    report = json.loads(capsys.readouterr().out)
    assert report["strict"] is True
    assert report["strict_ok"] is False


def test_cli_doctor_bypasses_full_dispatcher(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor_commands,
        "build_environment_report",
        lambda: {
            "ok": True,
            "python_executable": "python",
            "checks": [
                {"name": "python", "status": "ok", "message": "Python 3.14"}
            ],
        },
    )
    monkeypatch.setattr(
        cli_main,
        "handle_command",
        lambda args: pytest.fail("doctor should not import the full dispatcher"),
    )
    monkeypatch.setattr("sys.argv", ["toyougen", "doctor", "--json"])

    assert cli_main.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True


def test_importing_cli_doctor_does_not_import_pdf_renderer():
    import importlib
    import sys

    sys.modules.pop("fpdf", None)
    importlib.reload(doctor_commands)

    assert "fpdf" not in sys.modules


def test_requirements_define_clean_pdf_namespace_contract():
    requirements = (
        Path(__file__).parents[1] / "requirements.txt"
    ).read_text(encoding="utf-8").splitlines()
    normalized = [line.strip().lower() for line in requirements if line.strip()]

    assert any(line.startswith("fpdf2>=") for line in normalized)
    assert any(line.startswith("pillow>=") for line in normalized)
    assert not any(line == "fpdf" or line.startswith("fpdf==") for line in normalized)
