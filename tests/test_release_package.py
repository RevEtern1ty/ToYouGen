"""Check release archive membership, metadata and reproducibility."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

from scripts.build_release import _release_files, build_archive


def test_release_files_keep_application_and_omit_internal_audit_evidence(tmp_path: Path) -> None:
    paths = (
        "README.md",
        "core/app.py",
        "audit_input/input.pdf",
        "audit_reports/step/audit.md",
        "CODEX_TASK.md",
    )
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n", encoding="utf-8")
    subprocess.run(["git", "add", "--", *paths], cwd=tmp_path, check=True)

    assert _release_files(tmp_path) == [
        PurePosixPath("README.md"), PurePosixPath("core/app.py")
    ]


def test_release_archive_is_reproducible_and_self_describing(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "install.ps1").write_text("Write-Host 'install'\n", encoding="utf-8")
    (source / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    release = {
        "application": "ToYouGen",
        "version": "test-version",
        "data_schema_version": 1,
        "release_model": "windows-source-bootstrap",
        "delivery": {
            "internet_required_for_install": True,
            "package_index_required": True,
            "python_embedded": False,
            "wheelhouse_embedded": False,
            "ffmpeg_embedded": False,
            "offline_bundle": False,
        },
    }
    files = [PurePosixPath("module.py"), PurePosixPath("install.ps1")]
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"

    first_hash = build_archive(source, first, files, release)
    second_hash = build_archive(source, second, reversed(files), release)

    assert first_hash == second_hash
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first, "r") as archive:
        manifest = json.loads(
            archive.read(
                "ToYouGen-test-version/release-manifest.json"
            ).decode("utf-8")
        )
        assert [item["path"] for item in manifest["files"]] == [
            "install.ps1",
            "module.py",
        ]
        module = archive.read("ToYouGen-test-version/module.py")
        assert manifest["release_model"] == "windows-source-bootstrap"
        assert manifest["delivery"]["offline_bundle"] is False
    assert manifest["files"][1]["sha256"] == hashlib.sha256(module).hexdigest()
