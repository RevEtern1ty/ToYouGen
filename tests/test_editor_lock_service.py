import pytest

from core.application.artifacts.editor_lock_service import (
    EditorLockConflict,
    editor_artifact_lock_paths,
    ensure_editor_artifact_unlocked,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage import lock_store


def test_editor_lock_service_rejects_topic_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", tmp_path / "output")
    lock_store.lock_topic("demo")

    with pytest.raises(EditorLockConflict, match="Topic is locked"):
        ensure_editor_artifact_unlocked("demo", ArtifactRef(ArtifactKind.OUTLINE))


def test_editor_lock_service_rejects_text_factory_artifact_lock(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", tmp_path / "output")
    lock_store.lock_artifact("demo", "text_factory/artifacts/scenes")

    with pytest.raises(EditorLockConflict, match="Artifact is locked"):
        ensure_editor_artifact_unlocked("demo", ArtifactRef(ArtifactKind.SCENES))


def test_editor_lock_service_rejects_legacy_artifact_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", tmp_path / "output")
    lock_store.lock_artifact("demo", "scene_scripts.json")

    with pytest.raises(EditorLockConflict, match="Artifact is locked"):
        ensure_editor_artifact_unlocked(
            "demo",
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001"),
        )


def test_editor_artifact_lock_paths_include_item_specific_scene_script_path():
    paths = editor_artifact_lock_paths(
        ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001")
    )

    assert "text_factory/artifacts/scene_scripts" in paths
    assert "text_factory/artifacts/scene_scripts/scene_001" in paths
    assert "scene_scripts.json" in paths
