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


def test_job_alias_logs_and_retry_keep_history(cli):
    cli("project", "create", "work")
    job = cli("regenerate", "outline", "work", "--mock")
    job_id = job["job_id"]
    assert cli("job", "status", job_id, "--json") == job
    assert cli("jobs", "list", "--limit", "1")["jobs"][0]["job_id"] == job_id
    assert len(cli("job", "logs", job_id, "--tail", "1")["lines"]) == 1
    cli("job", "retry", job_id, expected=2)
    second = cli("job", "retry", job_id, "--yes")
    assert second["metadata"]["retry_of"] == job_id
    assert second["job_id"] != job_id
    assert cli("jobs", "status", job_id) == job


def test_reading_jobs_does_not_interrupt_an_active_worker(cli, tmp_path):
    from core.application.jobs import GenerationJobService
    from core.domain.artifacts.revision import ArtifactRef, ArtifactKind

    service = GenerationJobService(tmp_path / "runtime" / "outputs")
    pending = service.create_job("work", "regenerate_outline", ArtifactRef(ArtifactKind.OUTLINE))
    started = service.start(pending.job_id)
    assert cli("job", "status", pending.job_id)["status"] == "RUNNING"
    assert service.get_job(pending.job_id) == started
    assert cli("job", "cancel", pending.job_id)["status"] == "CANCEL_REQUESTED"


def test_prompt_aliases_use_the_canonical_template(cli):
    cli("project", "create", "work")
    assert len(cli("prompt", "list", "work")["templates"]) == 3
    assert cli("prompt", "validate", "work", "--stage", "scenes")["valid"]
    preview = cli("regenerate", "downstream", "work", "script_path", "--plan")
    assert "validation" in preview["outputs"]


def test_text_export_and_quality_do_not_bypass_the_video_gate(cli, tmp_path):
    from core.application.artifacts.approval_service import ApprovalService
    from core.application.artifacts.revision_service import ArtifactRevisionService
    from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
    from core.infrastructure.storage.approval_store import ApprovalStore
    from core.infrastructure.storage.revision_store import RevisionStore

    cli("project", "create", "work")
    root = tmp_path / "runtime"
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    store = RevisionStore(root / "outputs")
    revision = ArtifactRevisionService(store).create_revision("work", ref, "An approved draft.")
    ApprovalService(ApprovalStore(root / "outputs"), store).approve_revision("work", ref, revision.revision_id)
    report = cli("quality", "report", "work", "--strict", expected=4)
    assert not report["ok"]
    assert cli("quality", "validate", "work")["target_id"] == revision.revision_id
    result = cli("export", "final-script", "work", "--format", "md")
    assert result["target_id"] == revision.revision_id
    assert "An approved draft." in Path(result["path"]).read_text(encoding="utf-8")
    assert not cli("export", "video-package", "work", expected=4)["exported"]
    assert not cli("export", "video-package", "work", "--allow-incomplete")["exported"]
    assert not list((root / "exports").rglob("*.mp4"))


def test_topic_packages_require_confirmation_and_preserve_existing_files(cli, tmp_path):
    import zipfile

    cli("project", "create", "work")
    cli("regenerate", "outline", "work", "--mock")
    package = tmp_path / "demo.tygbackup"
    export = ("topic", "export", "work", "--file", str(package))
    assert cli(*export)["checksum_verified"]
    original = package.read_bytes()
    cli(*export, expected=2)
    assert package.read_bytes() == original
    with zipfile.ZipFile(package) as archive:
        assert not any("/output/" in name for name in archive.namelist())
    restore = ("topic", "import", "--file", str(package), "--topic", "copy")
    cli(*restore, expected=2)
    assert cli(*restore, "--yes")["generated_state_reset"]
    cli(*restore, "--yes", expected=2)
    result = cli("topic", "backup", "work", "--include-output", "--dir", str(tmp_path))
    with zipfile.ZipFile(result["path"]) as archive:
        assert any("/output/" in name for name in archive.namelist())
    package.write_bytes(b"invalid")
    cli("topic", "restore", "--file", str(package), "--yes", expected=2)
    assert sorted(p["topic_id"] for p in cli("project", "list")["projects"]) == ["copy", "work"]
