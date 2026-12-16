"""Prevent cleanup from removing history that is still referenced."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.application.artifacts.history_service import (
    ArtifactHistoryService,
    RevisionDeletionState,
)
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def _services(
    output_dir: Path,
    revision_ids: tuple[str, ...],
) -> tuple[ArtifactRevisionService, ArtifactHistoryService]:
    revision_store = RevisionStore(output_dir)
    identifiers = iter(revision_ids)
    revisions = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: next(identifiers),
    )
    history = ArtifactHistoryService(
        revision_store,
        DraftStore(output_dir),
    )
    return revisions, history


def test_revision_safety_distinguishes_unused_dependencies_and_current(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "outputs"
    revisions, history = _services(
        output_dir,
        ("rev_unused", "rev_used", "rev_current"),
    )
    artifact_ref = ArtifactRef(ArtifactKind.OUTLINE)
    for title in ("Unused", "Used", "Current"):
        revisions.create_revision("demo", artifact_ref, {"title": title})
    report_root = output_dir / "demo" / "quality"
    report_root.mkdir(parents=True)
    (report_root / "validation.json").write_text(
        json.dumps({"revision_id": "rev_used"}),
        encoding="utf-8",
    )

    analyses = {
        item.revision_id: item for item in history.analyze_revisions("demo", artifact_ref)
    }

    assert analyses["rev_unused"].state == RevisionDeletionState.SAFE_TO_DELETE
    assert analyses["rev_used"].state == RevisionDeletionState.IN_USE
    assert analyses["rev_used"].dependencies[0].kind == "validation"
    assert analyses["rev_current"].state == RevisionDeletionState.PROTECTED


def test_safe_delete_is_confirmed_rechecked_and_audited(tmp_path: Path) -> None:
    output_dir = tmp_path / "outputs"
    revisions, history = _services(output_dir, ("rev_old", "rev_current"))
    artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revisions.create_revision("demo", artifact_ref, "Old")
    revisions.create_revision("demo", artifact_ref, "Current")

    result = history.delete_revision(
        "demo",
        artifact_ref,
        "rev_old",
        confirmation="rev_old",
    )

    assert result["audit_logged"] is True
    assert [item.revision_id for item in revisions.list_revisions("demo", artifact_ref)] == [
        "rev_current"
    ]
    journals = list(
        (output_dir / "demo" / "text_factory" / "history_cleanup").glob(
            "cleanup_*.json"
        )
    )
    assert len(journals) == 1
    assert json.loads(journals[0].read_text(encoding="utf-8"))["status"] == "COMMITTED"
    with pytest.raises(ArtifactConflictError, match="PROTECTED"):
        history.delete_revision(
            "demo",
            artifact_ref,
            "rev_current",
            confirmation="rev_current",
        )


def test_unknown_reference_state_fails_closed(tmp_path: Path) -> None:
    output_dir = tmp_path / "outputs"
    revisions, history = _services(output_dir, ("rev_old", "rev_current"))
    artifact_ref = ArtifactRef(ArtifactKind.OUTLINE)
    revisions.create_revision("demo", artifact_ref, {"title": "Old"})
    revisions.create_revision("demo", artifact_ref, {"title": "Current"})
    broken = output_dir / "demo" / "broken.json"
    broken.parent.mkdir(parents=True, exist_ok=True)
    broken.write_text("{not-json", encoding="utf-8")

    analyses = {
        item.revision_id: item for item in history.analyze_revisions("demo", artifact_ref)
    }

    assert analyses["rev_old"].state == RevisionDeletionState.UNKNOWN
    assert analyses["rev_current"].state == RevisionDeletionState.PROTECTED


def test_project_cleanup_uses_preview_fingerprint_and_deletes_only_unused(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "outputs"
    revisions, history = _services(
        output_dir,
        ("rev_outline_old", "rev_outline_current", "rev_final_old", "rev_final_current"),
    )
    outline = ArtifactRef(ArtifactKind.OUTLINE)
    final_script = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revisions.create_revision("demo", outline, {"title": "Old"})
    revisions.create_revision("demo", outline, {"title": "Current"})
    revisions.create_revision("demo", final_script, "Old")
    revisions.create_revision("demo", final_script, "Current")

    preview = history.cleanup_preview("demo")
    result = history.clean_unused_history(
        "demo",
        expected_fingerprint=preview["fingerprint"],
        confirmation="DELETE_UNUSED_REVISIONS",
    )

    assert preview["found_count"] == 4
    assert preview["protected_count"] == 2
    assert preview["unused_count"] == 2
    assert result["deleted_count"] == 2
    assert [item.revision_id for item in revisions.list_revisions("demo", outline)] == [
        "rev_outline_current"
    ]
    assert [
        item.revision_id for item in revisions.list_revisions("demo", final_script)
    ] == ["rev_final_current"]


def test_in_use_revision_can_be_hidden_without_deletion(tmp_path: Path) -> None:
    output_dir = tmp_path / "outputs"
    revisions, history = _services(output_dir, ("rev_used", "rev_current"))
    artifact_ref = ArtifactRef(ArtifactKind.OUTLINE)
    revisions.create_revision("demo", artifact_ref, {"title": "Used"})
    revisions.create_revision("demo", artifact_ref, {"title": "Current"})
    report = output_dir / "demo" / "fact_check.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"revision_id": "rev_used"}), encoding="utf-8")

    history.set_hidden("demo", artifact_ref, "rev_used", hidden=True)
    analysis = {
        item.revision_id: item for item in history.analyze_revisions("demo", artifact_ref)
    }["rev_used"]

    assert analysis.state == RevisionDeletionState.IN_USE
    assert analysis.hidden is True
    assert revisions.get_revision("demo", artifact_ref, "rev_used").content == {
        "title": "Used"
    }
