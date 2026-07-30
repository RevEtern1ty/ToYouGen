from core.application.artifacts.compare_service import ArtifactCompareService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.revision_store import RevisionStore


def test_compare_service_returns_unified_diff_for_revision_content(tmp_path):
    store = RevisionStore(tmp_path / "output")
    ids = iter(["rev_left", "rev_right"])
    revision_service = ArtifactRevisionService(store, id_factory=lambda: next(ids))
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision_service.create_revision("demo", ref, {"title": "First"})
    revision_service.create_revision("demo", ref, {"title": "Second"})

    result = ArtifactCompareService(store).compare_revisions(
        "demo",
        ref,
        "rev_left",
        "rev_right",
    )

    assert result.changed is True
    assert result.left.revision_id == "rev_left"
    assert result.right.revision_id == "rev_right"
    assert "--- rev_left" in result.diff
    assert "+++ rev_right" in result.diff
    assert '-  "title": "First"' in result.diff
    assert '+  "title": "Second"' in result.diff


def test_compare_service_reports_unchanged_revisions(tmp_path):
    store = RevisionStore(tmp_path / "output")
    ids = iter(["rev_a", "rev_b"])
    revision_service = ArtifactRevisionService(store, id_factory=lambda: next(ids))
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision_service.create_revision("demo", ref, "same text")
    revision_service.create_revision("demo", ref, "same text")

    result = ArtifactCompareService(store).compare_revisions(
        "demo",
        ref,
        "rev_a",
        "rev_b",
    )

    assert result.changed is False
    assert result.diff == ""
