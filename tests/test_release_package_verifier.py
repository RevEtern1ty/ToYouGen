"""Reject damaged archives, unsafe paths and inconsistent manifests."""

from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
import zipfile

import pytest

from scripts.build_release import build_archive
from scripts.verify_release_package import verify_release_archive


DELIVERY = {
    "internet_required_for_install": True,
    "package_index_required": True,
    "python_embedded": False,
    "wheelhouse_embedded": False,
    "ffmpeg_embedded": False,
    "offline_bundle": False,
}


def _package(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source"
    source.mkdir()
    (source / "install.ps1").write_text("Write-Output ready\n", encoding="utf-8")
    release = {
        "application": "ToYouGen",
        "version": "test-version",
        "channel": "release-candidate",
        "data_schema_version": 1,
        "release_model": "windows-source-bootstrap",
        "intended_tag": "vtest-version",
        "platform": "Windows 10/11",
        "python": ">=3.10",
        "delivery": DELIVERY,
        "source_revision": "a" * 40,
    }
    archive = tmp_path / "ToYouGen-test-version-windows-source-bootstrap.zip"
    digest = build_archive(
        source,
        archive,
        [PurePosixPath("install.ps1")],
        release,
    )
    checksum = archive.with_suffix(".zip.sha256")
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    return archive, checksum


def test_release_package_verifier_checks_manifest_and_archive(tmp_path: Path) -> None:
    archive, checksum = _package(tmp_path)
    result = verify_release_archive(archive, checksum)
    assert result["status"] == "verified"
    assert result["manifest_verification"] == "passed"
    assert result["file_count"] == 1
    assert result["source_revision"] == "a" * 40


def test_release_package_verifier_rejects_archive_checksum_mismatch(
    tmp_path: Path,
) -> None:
    archive, checksum = _package(tmp_path)
    checksum.write_text(f"{'0' * 64}  {archive.name}\n", encoding="ascii")
    with pytest.raises(ValueError, match="does not match"):
        verify_release_archive(archive, checksum)


def test_release_package_verifier_rejects_unmanifested_member(
    tmp_path: Path,
) -> None:
    archive, checksum = _package(tmp_path)
    rewritten = tmp_path / "rewritten.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(rewritten, "w") as target:
        for info in source.infolist():
            target.writestr(info, source.read(info.filename))
        target.writestr("ToYouGen-test-version/untracked.txt", b"unexpected")
    archive.write_bytes(rewritten.read_bytes())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    with pytest.raises(ValueError, match="unmanifested"):
        verify_release_archive(archive, checksum)
