"""Enforce English permanent repository text with reasoned local exceptions."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import unicodedata
from typing import Iterable, Sequence


TEXT_SUFFIXES = {
    ".cfg",
    ".cmd",
    ".css",
    ".csv",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".mjs",
    ".ps1",
    ".py",
    ".sha256",
    ".sh",
    ".srt",
    ".toml",
    ".tsv",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
TEXT_FILENAMES = {
    ".dockerignore",
    ".gitattributes",
    ".gitignore",
    "Dockerfile",
    "LICENSE",
    "NOTICE",
}


@dataclass(frozen=True)
class AllowEntry:
    path_prefix: str
    reason: str


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    column: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}:{self.column}: {self.message}"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root; defaults to the parent of scripts/.",
    )
    parser.add_argument(
        "--allowlist",
        type=Path,
        default=Path(__file__).with_name("repository_language_allowlist.json"),
        help="Reasoned path-prefix allowlist.",
    )
    parser.add_argument(
        "--since-commit",
        help="Also check commit messages and intermediate files after this Git revision.",
    )
    return parser.parse_args(argv)


def load_allowlist(path: Path) -> tuple[AllowEntry, ...]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("version") != 1:
        raise ValueError("language allowlist version must be 1")
    raw_entries = document.get("entries")
    if not isinstance(raw_entries, list):
        raise ValueError("language allowlist entries must be a list")
    entries: list[AllowEntry] = []
    for index, raw in enumerate(raw_entries):
        if not isinstance(raw, dict):
            raise ValueError(f"allowlist entry {index} must be an object")
        prefix = str(raw.get("path_prefix", "")).replace("\\", "/").strip()
        reason = str(raw.get("reason", "")).strip()
        if not prefix or prefix.startswith("/") or ".." in PurePosixPath(prefix).parts:
            raise ValueError(f"allowlist entry {index} has an unsafe path_prefix")
        if not reason:
            raise ValueError(f"allowlist entry {index} requires a nonempty reason")
        prefix = prefix.rstrip("/")
        entries.append(AllowEntry(path_prefix=prefix, reason=reason))
    return tuple(entries)


def tracked_paths(root: Path) -> list[str]:
    manifest_path = root / "release-manifest.json"
    try:
        completed = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            capture_output=True,
            check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        if not manifest_path.is_file():
            raise RuntimeError(
                "repository language gate requires Git metadata or "
                "release-manifest.json"
            ) from None
        return _release_manifest_paths(manifest_path)
    paths = [
        item.decode("utf-8")
        for item in completed.stdout.split(b"\0")
        if item
    ]
    if not paths and manifest_path.is_file():
        return _release_manifest_paths(manifest_path)
    return paths


def _release_manifest_paths(manifest_path: Path) -> list[str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = manifest.get("files")
    if not isinstance(records, list):
        raise ValueError("release manifest files must be a list")
    paths = []
    for index, record in enumerate(records):
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            raise ValueError(f"release manifest file record {index} is invalid")
        paths.append(record["path"])
    return paths


def is_allowed(path: str, entries: Sequence[AllowEntry]) -> bool:
    normalized = path.replace("\\", "/")
    return any(
        normalized == entry.path_prefix.rstrip("/")
        or normalized.startswith(f"{entry.path_prefix.rstrip('/')}/")
        for entry in entries
    )


def script_name(character: str) -> str:
    # Unicode classifies the information icon in log messages as a lowercase letter.
    if character == "\N{INFORMATION SOURCE}" or not unicodedata.category(character).startswith("L"):
        return ""
    name = unicodedata.name(character, "UNKNOWN")
    if "LATIN" in name:
        return "LATIN"
    if "CYRILLIC" in name:
        return "CYRILLIC"
    if "GREEK" in name:
        return "GREEK"
    return name.split()[0]


def _token_at(line: str, offset: int) -> str:
    def token_character(value: str) -> bool:
        return unicodedata.category(value)[0] in {"L", "M"} or value in "_'-"

    start = offset
    end = offset + 1
    while start > 0 and token_character(line[start - 1]):
        start -= 1
    while end < len(line) and token_character(line[end]):
        end += 1
    return line[start:end]


def _character_message(character: str, token: str) -> str:
    codepoint = f"U+{ord(character):04X}"
    name = unicodedata.name(character, "UNKNOWN")
    token_scripts = {script_name(value) for value in token}
    token_scripts.discard("")
    if "LATIN" in token_scripts and any(value != "LATIN" for value in token_scripts):
        return (
            f"mixed-script token {token!r} contains non-Latin letter "
            f"{codepoint} {name}"
        )
    return f"non-Latin Unicode letter {codepoint} {name}"


def scan_text(path: str, text: str) -> list[Violation]:
    violations: list[Violation] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for offset, character in enumerate(line):
            current_script = script_name(character)
            if not current_script or current_script == "LATIN":
                continue
            token = _token_at(line, offset)
            violations.append(
                Violation(
                    path=path,
                    line=line_number,
                    column=offset + 1,
                    message=_character_message(character, token),
                )
            )
    return violations


def scan_filename(path: str) -> list[Violation]:
    violations: list[Violation] = []
    for offset, character in enumerate(path):
        current_script = script_name(character)
        if not current_script or current_script == "LATIN":
            continue
        violations.append(
            Violation(
                path=path,
                line=0,
                column=offset + 1,
                message=(
                    "filename contains non-Latin Unicode letter "
                    f"U+{ord(character):04X} "
                    f"{unicodedata.name(character, 'UNKNOWN')}"
                ),
            )
        )
    return violations


def _is_text_path(path: str) -> bool:
    pure = PurePosixPath(path)
    return pure.suffix.lower() in TEXT_SUFFIXES or pure.name in TEXT_FILENAMES


def _scan_file(path: str, data: bytes, *, revision: str = "") -> list[Violation] | None:
    # Cover new text formats automatically. Known source files must be UTF-8.
    if not _is_text_path(path) and b"\0" in data[:8192]:
        return None
    label = f"{revision}:{path}" if revision else path
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        return [Violation(label, 1, error.start + 1, "tracked text file is not valid UTF-8")]
    return scan_text(label, text)


def scan_history(root: Path, base: str, entries: Sequence[AllowEntry]) -> list[Violation]:
    """Catch messages and file versions that disappear before the final tree."""

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=root)

    log = git("log", "-z", "--format=%H%x00%B", "--end-of-options", f"{base}..HEAD", "--")
    records = iter(log.split(b"\0")[:-1])
    violations: list[Violation] = []
    seen: set[tuple[str, bytes]] = set()
    for raw_id, message in zip(records, records, strict=True):
        commit = raw_id.decode("ascii")
        label = commit[:12]
        violations.extend(scan_text(f"{label}:message", message.decode("utf-8")))
        # Compare merges with their first parent to include conflict resolutions.
        changes = git(
            "diff-tree", "-r", "-z", "--root", "--no-commit-id", "--no-renames",
            "--no-abbrev", "--diff-merges=first-parent", "--diff-filter=AMT", commit, "--",
        )
        fields = iter(changes.split(b"\0")[:-1])
        for header, raw_path in zip(fields, fields, strict=True):
            _, mode, _, blob, _ = header.split()
            path = raw_path.decode("utf-8")
            if (path, blob) in seen or is_allowed(path, entries):
                continue
            seen.add((path, blob))
            violations.extend(scan_filename(f"{label}:{path}"))
            if mode != b"160000":  # A submodule points to another commit.
                data = git("cat-file", "blob", blob.decode("ascii"))
                violations.extend(_scan_file(path, data, revision=label) or [])
    return violations


def scan_paths(
    root: Path,
    paths: Iterable[str],
    entries: Sequence[AllowEntry],
) -> tuple[list[Violation], int, int]:
    violations: list[Violation] = []
    checked_files = 0
    allowed_files = 0
    for raw_path in paths:
        path = raw_path.replace("\\", "/")
        if is_allowed(path, entries):
            allowed_files += 1
            continue
        violations.extend(scan_filename(path))
        file_path = root / Path(*PurePosixPath(path).parts)
        problems = _scan_file(path, file_path.read_bytes())
        if problems is not None:
            checked_files += 1
            violations.extend(problems)
    return violations, checked_files, allowed_files


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    entries = load_allowlist(args.allowlist.resolve())
    paths = tracked_paths(root)
    violations, checked_files, allowed_files = scan_paths(root, paths, entries)
    if args.since_commit:
        violations.extend(scan_history(root, args.since_commit, entries))
    if violations:
        for violation in violations:
            print(violation.render())
        print(
            f"repository language gate failed: {len(violations)} violation(s) "
            f"across {checked_files} checked text file(s); "
            f"{allowed_files} explicitly localized file(s) skipped",
            file=sys.stderr,
        )
        return 1
    print(
        f"repository language gate passed: {checked_files} text file(s) checked; "
        f"{allowed_files} explicitly localized file(s) skipped"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
