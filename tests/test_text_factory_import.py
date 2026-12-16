"""Verify lossless transfer and rollback using records in the previous main format."""

import json

import pytest

from core.application.artifacts.text_factory_import import import_text_factory
from core.application.topic.topic_initializer import init_topic
from core.domain.artifacts.revision import ArtifactRef, ArtifactKind, calculate_content_sha256
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def _write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def legacy(tmp_path):
    root = tmp_path / "old"
    init_topic("tiny", title="A project", data_dir=root / "data", topics_file=root / "topics.yaml")
    folder = root / "output" / "tiny" / "text_factory" / "artifacts"
    stamp = "2026-07-30T16:30:58Z"
    for kind, content in (
        ("final_script", "Approved"),
        ("scenes", {"scenes": [{"id": "intro", "title": "First scene"}]}),
    ):
        base = {"schema_version": 1, "artifact_ref": {"kind": kind, "item_id": None}}
        digest = calculate_content_sha256(content)
        _write(folder / kind / "revisions/rev_1/artifact.json", {
            **base, "created_at": stamp, "content": content, "content_sha256": digest,
            "source": "generated", "status": "generated", "revision_id": "rev_1",
            "generation_run_id": "job_1",
        })
        _write(folder / kind / "approved.json", {
            **base, "approved_target_id": "rev_1", "approved_target_kind": "revision",
            "approved_at": stamp, "approved_by": "user",
        })
        if kind == "final_script":
            _write(folder / kind / "drafts/current.json", {
                **base, "draft_id": "draft_current", "content": "Edited", "base_sha256": digest,
                "base_revision_id": "rev_1", "updated_at": stamp, "updated_by": "user",
                "editor_state": {}, "is_stale": False,
            })
    return root


def _snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_import_preserves_approval_draft_and_scene_identity(legacy, tmp_path):
    target = tmp_path / "fresh"
    before = _snapshot(legacy)
    summary = import_text_factory(legacy, target, "tiny")
    assert summary["revisions"] == summary["approvals"] == 2
    assert summary["drafts"] == 1
    output = target / "outputs"
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    original = RevisionStore(output).load_revision("tiny", ref, "rev_1")
    assert original.generation_run_id == "job_1"
    assert original.content == "Approved"
    assert ApprovalStore(output).load_approval("tiny", ref).approved_content_sha256 == original.content_sha256
    assert DraftStore(output).load_current_draft("tiny", ref).content == "Edited"
    assert ApprovalStore(output).load_approval("tiny", ArtifactRef(ArtifactKind.SCENE, "intro"))
    after = _snapshot(target)
    with pytest.raises(ValidationError):
        import_text_factory(legacy, target, "tiny")
    assert _snapshot(target) == after
    assert _snapshot(legacy) == before


@pytest.mark.parametrize("file,field", [
    ("artifact.json", "content"), ("approved.json", "approved_target_id"),
    ("current.json", "base_sha256"), ("artifact.json", "revision_id"),
])
def test_bad_import_never_publishes_a_partial_runtime(legacy, tmp_path, file, field):
    path = next(legacy.rglob(file))
    data = json.loads(path.read_text(encoding="utf-8"))
    data[field] = "changed"
    _write(path, data)
    before = _snapshot(legacy)
    target = tmp_path / "fresh"
    with pytest.raises((ValidationError, FileNotFoundError)):
        import_text_factory(legacy, target, "tiny")
    assert not target.exists()
    assert _snapshot(legacy) == before
