"""Verify immutable revision writes and history lookups."""

from datetime import datetime, timezone

import pytest

from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    RevisionSource,
    calculate_content_sha256,
)
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_revision_service_persists_immutable_revision(tmp_path):
    store = RevisionStore(tmp_path / "output")
    service = ArtifactRevisionService(
        store,
        clock=lambda: datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
        id_factory=lambda: "rev_001",
    )
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    content = {"title": "Demo", "sections": []}

    revision = service.create_revision(
        "demo",
        ref,
        content,
        source=RevisionSource.GENERATED,
        provider="mock",
        status="generated",
    )

    path = (
        tmp_path
        / "output"
        / "demo"
        / "text_factory"
        / "artifacts"
        / "outline"
            / "revisions"
            / "rev_001"
            / "revision.json"
        )
    assert path.is_file()
    assert revision.content_sha256 == calculate_content_sha256(content)
    assert store.load_revision("demo", ref, "rev_001").content == content

    with pytest.raises(FileExistsError):
        store.save_revision("demo", revision)


def test_revision_store_lists_revisions_for_artifact_ref(tmp_path):
    store = RevisionStore(tmp_path / "output")
    service = ArtifactRevisionService(store, id_factory=lambda: "rev_a")
    ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_004")

    assert store.has_revisions("demo", ref) is False
    service.create_revision("demo", ref, {"narration": "First"})

    revisions = store.list_revisions("demo", ref)

    assert [revision.revision_id for revision in revisions] == ["rev_a"]
    assert store.has_revisions("demo", ref) is True
    assert (
        tmp_path
        / "output"
        / "demo"
        / "text_factory"
        / "artifacts"
        / "scene_scripts"
        / "scene_004"
        / "revisions"
    ).is_dir()


def test_revision_listing_uses_timestamp_order_not_timestamp_text(tmp_path):
    output_dir = tmp_path / "output"
    store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    later = ArtifactRevisionService(
        store,
        clock=lambda: datetime(
            2026,
            7,
            1,
            12,
            0,
            0,
            500000,
            tzinfo=timezone.utc,
        ),
        id_factory=lambda: "rev_later",
    ).create_revision("demo", ref, {"title": "Later"})
    earlier = ArtifactRevisionService(
        store,
        clock=lambda: datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc),
        id_factory=lambda: "rev_earlier",
    ).create_revision("demo", ref, {"title": "Earlier"})

    revisions = store.list_revisions("demo", ref)
    resolved = ArtifactResolutionService(output_dir).resolve("demo", ref)

    assert [revision.revision_id for revision in revisions] == [
        earlier.revision_id,
        later.revision_id,
    ]
    assert resolved.target_id == later.revision_id


def test_revision_listing_cache_invalidates_for_new_revision_id(tmp_path):
    output_dir = tmp_path / "output"
    store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    ArtifactRevisionService(
        store,
        id_factory=lambda: "rev_first",
    ).create_revision("demo", ref, {"title": "First"})
    assert [item.revision_id for item in store.list_revisions("demo", ref)] == [
        "rev_first"
    ]

    external_store = RevisionStore(output_dir)
    ArtifactRevisionService(
        external_store,
        id_factory=lambda: "rev_second",
    ).create_revision("demo", ref, {"title": "Second"})

    assert [item.revision_id for item in store.list_revisions("demo", ref)] == [
        "rev_first",
        "rev_second",
    ]


@pytest.mark.parametrize("topic", ["../demo", "demo/topic", ""])
def test_revision_store_rejects_unsafe_topic_ids(tmp_path, topic):
    store = RevisionStore(tmp_path / "output")
    ref = ArtifactRef(ArtifactKind.OUTLINE)

    with pytest.raises(ValidationError):
        store.list_revisions(topic, ref)


@pytest.mark.parametrize("item_id", ["../scene", "scene/004", ""])
def test_revision_store_rejects_unsafe_artifact_item_ids(tmp_path, item_id):
    store = RevisionStore(tmp_path / "output")

    with pytest.raises((TypeError, ValueError)):
        store.list_revisions("demo", ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id))
