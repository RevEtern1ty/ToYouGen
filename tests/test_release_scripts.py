"""Check Windows bootstrap scripts and their shared launch contract."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SCRIPTS = (
    "install.ps1",
    "update.ps1",
    "start.ps1",
    "stop.ps1",
    "doctor.ps1",
    "backup.ps1",
    "restore.ps1",
    "uninstall.ps1",
    "scripts/qualify_windows_source_bootstrap.ps1",
)


def test_dependency_lock_matches_recorded_checksum_in_worktree() -> None:
    lock_path = ROOT / "requirements-lock.txt"
    checksum_path = ROOT / "requirements-lock.sha256"
    expected = checksum_path.read_text(encoding="ascii").split()[0]

    assert hashlib.sha256(lock_path.read_bytes()).hexdigest() == expected


def test_installer_and_updater_check_the_lock_before_installing() -> None:
    for script in ("install.ps1", "update.ps1"):
        source = (ROOT / script).read_text(encoding="utf-8")
        assert source.index("Assert-ToYouGenRequirementsLock -Context $Context") < source.index("-m pip install")


def test_release_scripts_are_present_and_avoid_global_environment_changes() -> None:
    missing = [name for name in REQUIRED_SCRIPTS if not (ROOT / name).is_file()]
    # Later release-script commits must complete this exact public contract.
    assert not missing, "missing release scripts: " + ", ".join(missing)
    sources = "\n".join(
        (ROOT / name).read_text(encoding="utf-8") for name in REQUIRED_SCRIPTS
    )
    assert "TOYOUGEN_RUNTIME_ROOT" in (
        ROOT / "scripts" / "release_common.ps1"
    ).read_text(encoding="utf-8")
    assert "setx" not in sources.lower()
    assert "--user" not in sources.lower()
    assert "ErrorActionPreference" in sources
    install = (ROOT / "install.ps1").read_text(encoding="utf-8")
    assert "requirements-lock.sha256" in (
        ROOT / "scripts" / "release_common.ps1"
    ).read_text(encoding="utf-8")
    assert "requires internet access to a Python package index" in install
    assert "offline bundle" in install
    qualification = (
        ROOT / "scripts" / "qualify_windows_source_bootstrap.ps1"
    ).read_text(encoding="utf-8")
    assert "CleanVM" in qualification
    assert "SameHostIsolatedRoot" in qualification
    assert "verify_release_package.py" in qualification
    assert "test_real_ffmpeg_rendering.py" in qualification
    assert "FFmpegPath and FFprobePath must be supplied together" in qualification
    assert "TOYOUGEN_FFMPEG_PATH" in qualification
    assert "backup.ps1" in qualification
    assert "restore.ps1" in qualification
    assert "no_live_provider_calls" in qualification
    common = (ROOT / "scripts" / "release_common.ps1").read_text(encoding="utf-8")
    assert "function Remove-ToYouGenStateFile" in common
    assert "[System.IO.File]::Delete" in common


@pytest.mark.skipif(
    shutil.which("powershell.exe") is None,
    reason="Windows PowerShell is required for release script parsing",
)
def test_release_scripts_parse_in_windows_powershell() -> None:
    quoted = ",".join(f"'{ROOT / name}'" for name in REQUIRED_SCRIPTS)
    command = (
        f"$files=@({quoted});"
        "foreach($file in $files){"
        "$tokens=$null;$errors=$null;"
        "[System.Management.Automation.Language.Parser]::ParseFile("
        "$file,[ref]$tokens,[ref]$errors)|Out-Null;"
        "if($errors.Count){$errors|ForEach-Object{$_.Message};exit 1}}"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(
    shutil.which("powershell.exe") is None,
    reason="The native checksum gate needs Windows PowerShell",
)
def test_windows_bootstrap_rejects_an_edited_lock(tmp_path):
    lock = tmp_path / "visitor dependencies.txt"
    checksum = tmp_path / "visitor dependencies.sha256"
    lock.write_bytes((ROOT / "requirements-lock.txt").read_bytes())
    checksum.write_bytes((ROOT / "requirements-lock.sha256").read_bytes())
    command = r"""
$ErrorActionPreference = 'Stop'
. .\scripts\release_common.ps1
$context = [pscustomobject]@{
    Requirements = $env:DEMO_TEST_LOCK
    RequirementsChecksum = $env:DEMO_TEST_CHECKSUM
}
Assert-ToYouGenRequirementsLock -Context $context
"""

    def verify():
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            cwd=ROOT, capture_output=True,
            env={**os.environ, "DEMO_TEST_LOCK": str(lock), "DEMO_TEST_CHECKSUM": str(checksum)},
        )

    valid = verify()
    assert valid.returncode == 0, valid.stderr
    # Change only the disposable copy and require a checksum-specific failure.
    lock.write_bytes(lock.read_bytes() + b"# unexpected change\n")
    invalid = verify()
    assert invalid.returncode != 0
    assert b"does not match" in invalid.stderr
