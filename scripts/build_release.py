"""Build a deterministic source archive and its release manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable


FIXED_ZIP_TIME = (2020, 1, 1, 0, 0, 0)
CHUNK_BYTES = 1024 * 1024


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a deterministic ToYouGen source release archive."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source = args.source.resolve()
    _require_clean_revision(source)
    release = json.loads((source / "release.json").read_text(encoding="utf-8"))
    _validate_release_contract(release)
    release["source_revision"] = _git_revision(source)
    version = str(release["version"])
    files = _release_files(source)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"ToYouGen-{version}-windows-source-bootstrap.zip"
    digest = build_archive(source, archive, files, release)
    checksum_path = archive.with_suffix(archive.suffix + ".sha256")
    checksum_path.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(
        json.dumps(
            {
                "archive": str(archive),
                "sha256": digest,
                "size_bytes": archive.stat().st_size,
                "file_count": len(files) + 1,
                "source_revision": release["source_revision"],
            },
            indent=2,
        )
    )
    return 0


def build_archive(
    source: Path,
    archive: Path,
    files: Iterable[PurePosixPath],
    release: dict[str, object],
) -> str:
    source = source.resolve()
    paths = sorted(set(files), key=str)
    prefix = f"ToYouGen-{release['version']}"
    records = []
    for relative in paths:
        path = source.joinpath(*relative.parts)
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"unsafe or missing release file: {relative}")
        records.append(
            {
                "path": relative.as_posix(),
                "size_bytes": path.stat().st_size,
                "sha256": _file_sha256(path),
            }
        )
    manifest = {
        "application": release["application"],
        "version": release["version"],
        "channel": release.get("channel"),
        "data_schema_version": release["data_schema_version"],
        "release_model": release["release_model"],
        "intended_tag": release.get("intended_tag"),
        "platform": release.get("platform"),
        "python": release.get("python"),
        "delivery": release.get("delivery"),
        "source_revision": release.get("source_revision"),
        "files": records,
    }
    archive.parent.mkdir(parents=True, exist_ok=True)
    temporary = archive.with_suffix(archive.suffix + ".tmp")
    try:
        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
        ) as target:
            for relative in paths:
                payload = source.joinpath(*relative.parts).read_bytes()
                _write_member(target, f"{prefix}/{relative.as_posix()}", payload)
            _write_member(
                target,
                f"{prefix}/release-manifest.json",
                (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode(
                    "utf-8"
                ),
            )
        temporary.replace(archive)
    finally:
        temporary.unlink(missing_ok=True)
    return _file_sha256(archive)


def _release_files(source: Path) -> list[PurePosixPath]:
    completed = subprocess.run(
        [
            "git", "ls-files", "-z", "--", ".",
            ":(exclude,top)audit_input",
            ":(exclude,top)audit_reports",
            ":(exclude,top)CODEX_TASK.md",
        ],
        cwd=source,
        capture_output=True,
        check=True,
    )
    return [
        PurePosixPath(value.decode("utf-8"))
        for value in completed.stdout.split(b"\0")
        if value
    ]


def _git_revision(source: Path) -> str:
    completed = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=source,
        capture_output=True,
        check=True,
        text=True,
    )
    return completed.stdout.strip()


def _require_clean_revision(source: Path) -> None:
    completed = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=source,
        capture_output=True,
        check=True,
        text=True,
    )
    if completed.stdout.strip():
        raise ValueError("release packaging requires a clean tracked revision")


def _validate_release_contract(release: dict[str, object]) -> None:
    if release.get("release_model") != "windows-source-bootstrap":
        raise ValueError("release_model must be windows-source-bootstrap")
    delivery = release.get("delivery")
    if not isinstance(delivery, dict):
        raise ValueError("release delivery contract is missing")
    expected = {
        "internet_required_for_install": True,
        "package_index_required": True,
        "python_embedded": False,
        "wheelhouse_embedded": False,
        "ffmpeg_embedded": False,
        "offline_bundle": False,
    }
    if delivery != expected:
        raise ValueError("release delivery contract is inconsistent")


def _write_member(archive: zipfile.ZipFile, name: str, payload: bytes) -> None:
    info = zipfile.ZipInfo(name, FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    archive.writestr(info, payload, compresslevel=9)


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
