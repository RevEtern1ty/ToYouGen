"""Verify language checks and the documented localization exceptions."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts.check_repository_language import (
    AllowEntry,
    is_allowed,
    load_allowlist,
    scan_filename,
    scan_history,
    scan_paths,
    scan_text,
    tracked_paths,
)


ROOT = Path(__file__).resolve().parents[1]


def test_current_tracked_repository_obeys_language_policy() -> None:
    entries = load_allowlist(ROOT / "scripts" / "repository_language_allowlist.json")
    violations, checked, allowed = scan_paths(ROOT, tracked_paths(ROOT), entries)
    assert violations == []
    assert checked > 100
    assert {entry.path_prefix for entry in entries} == {"ui/frontend/i18n/ru.json"}
    assert allowed == 1


def test_non_latin_and_mixed_script_text_has_precise_diagnostics() -> None:
    text = "clean Latin\npyth\u043en\n\u03b1lpha\n"
    violations = scan_text("docs/example.md", text)
    assert len(violations) == 2
    assert violations[0].line == 2
    assert violations[0].column == 5
    assert "mixed-script token" in violations[0].message
    assert "U+043E" in violations[0].message
    assert "CYRILLIC SMALL LETTER O" in violations[0].message
    assert "U+03B1" in violations[1].message


def test_latin_diacritics_and_unicode_symbols_are_allowed() -> None:
    assert scan_text("docs/example.md", "Cafe\u0301, naive, \u2192, \u2713, \u2139\ufe0f\n") == []


def test_filename_non_latin_letter_is_rejected() -> None:
    violations = scan_filename("docs/\u03b1udit.md")
    assert len(violations) == 1
    assert violations[0].line == 0
    assert "U+03B1" in violations[0].message


def test_launchers_and_unlisted_text_formats_are_checked(tmp_path: Path) -> None:
    sources = ["try.cmd", "browser.mjs", "Dockerfile", ".dockerignore", "guide.adoc"]
    for path in sources:
        (tmp_path / path).write_text("Example \u0430", encoding="utf-8")
    (tmp_path / "icon.png").write_bytes(b"\x89PNG\x00\xff")

    violations, checked, allowed = scan_paths(tmp_path, [*sources, "icon.png"], [])

    assert [item.path for item in violations] == sources
    assert (checked, allowed) == (len(sources), 0)


@pytest.mark.skipif(shutil.which("git") is None, reason="Commit checks need Git")
def test_history_detects_a_removed_note_and_mixed_script_commit(tmp_path: Path) -> None:
    def git(*args: str, message: str = "") -> str:
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
             "-c", "commit.gpgsign=false", *args],
            cwd=tmp_path, input=message.encode("utf-8"),
        ).decode("utf-8").strip()

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-F", "-", message="Earlier \u0430")
    base = git("rev-parse", "HEAD")

    # A clean final checkout can still hide a note in an earlier revision.
    note = tmp_path / "review notes.md"
    note.write_text("\u0430", encoding="utf-8")
    (tmp_path / "ru.json").write_text('{"label": "\u0430"}', encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-F", "-", message="fix(\u0441ore): save draft\n\nNote \u0430")
    revision = git("rev-parse", "HEAD")[:12]
    git("rm", "-q", note.name)
    git("commit", "-q", "-m", "Remove working notes")

    entries = [AllowEntry("ru.json", "Localized interface")]
    violations = scan_history(tmp_path, base, entries)
    assert [(item.path, item.line) for item in violations] == [
        (f"{revision}:message", 1),
        (f"{revision}:message", 3),
        (f"{revision}:{note.name}", 1),
    ]
    assert scan_history(tmp_path, "HEAD", entries) == []


def test_reasoned_allowlist_skips_only_its_path_prefix(tmp_path: Path) -> None:
    localized = tmp_path / "localized"
    localized.mkdir()
    (localized / "report.md").write_text("\u041e\u0442\u0447\u0435\u0442\n", encoding="utf-8")
    (tmp_path / "code.md").write_text("\u041e\u0442\u0447\u0435\u0442\n", encoding="utf-8")
    entries = (AllowEntry("localized/", "Operator-facing localized evidence."),)
    violations, checked, allowed = scan_paths(
        tmp_path,
        ["localized/report.md", "code.md"],
        entries,
    )
    assert checked == 1
    assert allowed == 1
    assert violations
    assert {item.path for item in violations} == {"code.md"}


def test_allowlist_supports_an_exact_file_without_allowing_siblings() -> None:
    entries = (AllowEntry("ui/frontend/i18n/ru.json", "Russian catalog."),)

    assert is_allowed("ui/frontend/i18n/ru.json", entries)
    assert not is_allowed("ui/frontend/i18n/ru.json.bak", entries)
    assert not is_allowed("ui/frontend/i18n/other.json", entries)


def test_allowlist_requires_a_reason_and_safe_prefix(tmp_path: Path) -> None:
    path = tmp_path / "allowlist.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "entries": [{"path_prefix": "../docs", "reason": ""}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unsafe path_prefix"):
        load_allowlist(path)


def test_release_manifest_is_used_when_git_metadata_is_absent(
    tmp_path: Path,
) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "release.md").write_text("Release notes\n", encoding="utf-8")
    (tmp_path / "release-manifest.json").write_text(
        json.dumps({"files": [{"path": "docs/release.md"}]}),
        encoding="utf-8",
    )
    assert tracked_paths(tmp_path) == ["docs/release.md"]


def test_python_modules_explain_their_purpose() -> None:
    import ast

    from scripts.check_repository_language import tracked_paths

    root = Path(__file__).resolve().parents[1]
    missing = []
    for path in tracked_paths(root):
        if not path.endswith(".py"):
            continue
        tree = ast.parse((root / path).read_text(encoding="utf-8-sig"), filename=path)
        if not ast.get_docstring(tree):
            missing.append(path)

    assert not missing, f"Missing module docstrings: {missing}"
