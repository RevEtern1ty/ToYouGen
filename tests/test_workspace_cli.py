"""Exercise the public CLI in a clean runtime, including JSON and safe failure paths."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.fixture
def cli(tmp_path: Path):
    root = tmp_path / "runtime"
    env = {**os.environ, "TOYOUGEN_RUNTIME_ROOT": str(root), "PYTHONUTF8": "1"}

    def run(*arguments: str, expected: int = 0):
        result = subprocess.run(
            [sys.executable, "-m", "cli.main", *arguments],
            cwd=Path(__file__).resolve().parents[1], env=env, capture_output=True,
            encoding="utf-8", timeout=45,
        )
        assert result.returncode == expected, (arguments, result.stdout, result.stderr)
        assert "Traceback" not in result.stderr
        if result.stdout.strip():
            return json.loads(result.stdout)
        return None

    return run


def test_project_identity_and_dry_run(cli):
    created = cli("project", "create", "work", "--title", "A book", "--json")
    assert created["topic_id"] == "work"
    cli("project", "rename", "work", "A new title")
    assert cli("project", "inspect", "work")["title"] == "A new title"
    assert cli("project", "archive", "work")["archived"]
    assert cli("project", "restore", "work")["status"] == "draft"
    assert cli("project", "delete", "work", "--dry-run")["would_delete"]
    assert cli("project", "list")["projects"][0]["topic_id"] == "work"
    cli("project", "delete", "work", expected=2)


def test_cli_tracks_the_approved_revision_through_restore(cli):
    cli("project", "create", "sample")
    job = cli("regenerate", "outline", "sample", "--mock")
    rid, = job["result_revision_ids"]
    ref = ("sample", "--kind", "outline")
    entry = cli("artifact", "history", *ref)["revisions"][0]
    assert entry["generation_run_id"] == job["job_id"]
    assert entry["revision_id"] == rid
    cli("artifact", "approve", *ref, "--target", "revision", "--id", rid)
    assert cli("artifact", "current", *ref)["target_id"] == rid
    assert cli("artifact", "materialize", *ref)["revision_id"] == rid
    assert not cli("artifact", "stale", "sample")["count"]
    draft = cli("artifact", "restore", *ref, "--revision", rid, "--no-approve")
    assert draft["approval"] is None
    assert cli("artifact", "current", *ref)["target_id"] == rid
    cli("artifact", "restore", *ref, "--revision", rid, expected=2)
    assert cli("artifact", "approve", *ref, "--target", "draft")["approved_revision_id"] != rid
