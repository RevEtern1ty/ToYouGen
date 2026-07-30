from PIL import Image

from core.pipeline.artifacts.artifacts import THUMBNAIL_PATH
from core.pipeline.artifacts.validation import validate_artifact
from core.service import artifact_service


def test_attach_thumbnail_converts_source_image_to_canonical_jpeg(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    source_dir = tmp_path / "inputs"
    source_dir.mkdir()
    source_path = source_dir / "thumbnail.png"
    Image.new("RGBA", (1280, 720), (20, 40, 80, 255)).save(source_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(artifact_service, "OUTPUT_DIR", output_root)

    report = artifact_service.attach_thumbnail_artifact(
        "demo",
        "inputs/thumbnail.png",
    )

    thumbnail_path = output_root / "demo" / "thumbnail.jpg"
    metadata_path = output_root / "demo" / "thumbnail.json"
    assert report["key"] == THUMBNAIL_PATH
    assert report["path"] == str(thumbnail_path)
    assert thumbnail_path.exists()
    assert metadata_path.exists()
    assert report["metadata"]["width"] == 1280
    assert report["metadata"]["height"] == 720
    assert report["metadata"]["warnings"] == []

    with Image.open(thumbnail_path) as image:
        assert image.format == "JPEG"
        assert image.size == (1280, 720)
    validate_artifact(THUMBNAIL_PATH, thumbnail_path)


def test_attach_thumbnail_rejects_paths_outside_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(artifact_service, "OUTPUT_DIR", tmp_path / "output")

    try:
        artifact_service.attach_thumbnail_artifact("demo", "../thumbnail.png")
    except Exception as exc:
        assert "must not contain '..'" in str(exc)
    else:
        raise AssertionError("Expected invalid thumbnail source path to be rejected")
