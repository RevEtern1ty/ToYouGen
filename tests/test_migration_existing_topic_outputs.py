"""Verify migration of existing topic outputs into revision history."""

import json
from datetime import datetime, timezone

import pytest

from core.application.artifacts.migration_service import ArtifactMigrationService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_migration_creates_initial_revisions_and_approval_pointers(tmp_path):
    output_dir = tmp_path / "output"
    _write_legacy_topic_outputs(output_dir / "demo")
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    service = ArtifactMigrationService(
        output_dir,
        revision_store,
        approval_store,
        clock=lambda: datetime(2026, 7, 1, 15, 0, tzinfo=timezone.utc),
    )

    result = service.migrate_topic("demo")

    assert set(result.created_revisions) == {
        "rev_migrated_outline",
        "rev_migrated_scene_plan",
        "rev_migrated_scene_scene_001",
        "rev_migrated_scene_script_scene_001",
        "rev_migrated_final_script",
    }
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    outline_revision = revision_store.load_revision(
        "demo",
        outline_ref,
        "rev_migrated_outline",
    )
    assert outline_revision.source == RevisionSource.MIGRATED
    assert outline_revision.metadata == {"legacy_path": "outline.json"}
    assert approval_store.load_approval("demo", outline_ref).approved_target_kind == (
        ApprovalTargetKind.REVISION
    )

    scene_script_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001")
    scene_revision = revision_store.load_revision(
        "demo",
        scene_script_ref,
        "rev_migrated_scene_script_scene_001",
    )
    assert scene_revision.content["narration"] == "Opening narration."
    assert approval_store.load_approval(
        "demo",
        scene_script_ref,
    ).approved_target_id == "rev_migrated_scene_script_scene_001"

    final_revision = revision_store.load_revision(
        "demo",
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        "rev_migrated_final_script",
    )
    assert final_revision.content == "Title: Demo\n\nScene 1: Opening\n"


def test_migration_is_idempotent_and_preserves_existing_approval(tmp_path):
    output_dir = tmp_path / "output"
    _write_legacy_topic_outputs(output_dir / "demo")
    service = ArtifactMigrationService(output_dir)

    first = service.migrate_topic("demo")
    second = service.migrate_topic("demo")

    assert first.created_revisions
    assert second.created_revisions == []
    assert second.created_approvals == []
    assert "revision:rev_migrated_outline" in second.skipped
    assert "approval:outline" in second.skipped


def test_migration_fails_closed_when_selected_artifact_differs(tmp_path):
    output_dir = tmp_path / "output"
    topic_root = output_dir / "demo"
    _write_legacy_topic_outputs(topic_root)
    _write_json(
        topic_root / "text_generation" / "outline_selected.json",
        {**_outline(), "title": "Different"},
    )

    with pytest.raises(ValidationError, match="outline.json does not match"):
        ArtifactMigrationService(output_dir).migrate_topic("demo")


def _write_legacy_topic_outputs(topic_root):
    topic_root.mkdir(parents=True)
    text_generation_dir = topic_root / "text_generation"
    text_generation_dir.mkdir()

    _write_json(topic_root / "outline.json", _outline())
    _write_json(text_generation_dir / "outline_selected.json", _outline())
    _write_json(topic_root / "scenes.json", _scenes())
    _write_json(text_generation_dir / "scenes_selected.json", _scenes())
    _write_json(topic_root / "scene_scripts.json", _scene_scripts())
    _write_json(
        text_generation_dir / "scene_scripts_selected.json",
        _scene_scripts(),
    )
    (topic_root / "script.txt").write_text(
        "Title: Demo\n\nScene 1: Opening\n",
        encoding="utf-8",
    )


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _outline():
    return {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [],
    }


def _scenes():
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "section_id": "section_001",
                "order": 1,
                "title": "Opening",
                "narration_goal": "Open.",
                "narration": "",
                "duration_sec_estimate": 60,
                "visual_summary": "Opening visual.",
                "mood": "documentary",
                "image_count": 1,
                "fact_claim_ids": [],
                "status": "planned",
            }
        ],
    }


def _scene_scripts():
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": "Opening narration.",
                "word_count": 2,
                "estimated_duration_sec": 60,
                "status": "written",
            }
        ],
    }
