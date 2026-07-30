import json
from pathlib import Path

import pytest

import core.production.assets.generate_images as generate_images
import core.production.assets.tts_generate as tts_generate
import core.production.products.etsy.generate_markdown as generate_markdown
import core.production.products.etsy.generate_pdf as generate_pdf
from core.production.products.etsy.generate_markdown import build_markdown
import core.production.products.video.generate_metadata as generate_metadata
import core.production.products.video.generate_shorts as generate_shorts
import core.production.products.video.generate_subtitles as generate_subtitles
import core.production.products.video.generate_video as generate_video
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.artifacts import (
    AUDIO_META_PATH,
    AUDIO_PATH,
    IMAGES_DIR,
    METADATA_PATH,
    PDF_PATH,
    SHORTS_DIR,
    SUBTITLES_PATH,
    VIDEO_PATH,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.validate_script import MIN_SCRIPT_CHARS
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError


def test_missing_asset_inputs_raise_controlled_validation_errors(tmp_path, monkeypatch):
    _patch_output_root(tmp_path, monkeypatch)

    with pytest.raises(ValidationError, match="script_path artifact missing"):
        tts_generate.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="script_path artifact missing"):
        generate_images.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="audio_path artifact missing"):
        generate_video.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="video_path artifact missing"):
        generate_shorts.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="script_path artifact missing"):
        generate_metadata.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="video_path artifact missing"):
        generate_metadata.run(
            "demo",
            artifacts={"script_path": "script.txt"},
            mock=True,
        )

    with pytest.raises(ValidationError, match="script_path artifact missing"):
        generate_subtitles.run("demo", artifacts={}, mock=True)

    with pytest.raises(ValidationError, match="video_path artifact missing"):
        generate_subtitles.run(
            "demo",
            artifacts={"script_path": "script.txt"},
            mock=True,
        )


def test_real_asset_modes_fail_before_writing_partial_outputs(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one\nScene two", encoding="utf-8")

    with pytest.raises(GenerationError, match="Real TTS"):
        tts_generate.run("demo", {"script_path": str(script_path)}, mock=False)
    assert not (topic_dir / "audio.mp3").exists()

    with pytest.raises(GenerationError, match="Real image"):
        generate_images.run("demo", {"script_path": str(script_path)}, mock=False)
    assert not (topic_dir / "images").exists()

    audio_path = topic_dir / "audio.mp3"
    audio_path.write_bytes(b"audio")
    images_dir = topic_dir / "images"
    images_dir.mkdir()
    (images_dir / "image_01.png").write_bytes(b"image")

    with pytest.raises(GenerationError, match="Real video"):
        generate_video.run(
            "demo",
            {"audio_path": str(audio_path), "images_dir": str(images_dir)},
            mock=False,
        )
    assert not (topic_dir / "video.mp4").exists()

    source_video = topic_dir / "source.mp4"
    source_video.write_bytes(b"video")
    with pytest.raises(GenerationError, match="Real shorts"):
        generate_shorts.run(
            "demo",
            {"video_path": str(source_video)},
            mock=False,
        )
    assert not (topic_dir / "shorts").exists()


def test_mock_asset_chain_produces_discoverable_artifacts(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one\nScene two", encoding="utf-8")

    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run("demo", {"script_path": str(script_path)}, mock=True)
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    generate_shorts.run("demo", {"video_path": video["video_path"]}, mock=True)
    generate_subtitles.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": video["video_path"],
        },
        mock=True,
    )

    artifacts = discover_artifacts(topic_dir)
    assert AUDIO_PATH in artifacts
    assert AUDIO_META_PATH in artifacts
    assert IMAGES_DIR in artifacts
    assert VIDEO_PATH in artifacts
    assert SHORTS_DIR in artifacts
    assert SUBTITLES_PATH in artifacts


def test_audio_metadata_is_bound_to_script_and_audio_bytes(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )

    result = tts_generate.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    metadata = json.loads(
        Path(result["audio_meta_path"]).read_text(encoding="utf-8")
    )

    assert len(metadata["script_sha256"]) == 64
    assert len(metadata["audio_sha256"]) == 64
    assert AUDIO_META_PATH in discover_artifacts(topic_dir)

    script_path.write_text(
        "Scene two has enough stable narration.",
        encoding="utf-8",
    )
    assert AUDIO_META_PATH not in discover_artifacts(topic_dir)

    result = tts_generate.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    audio_path = Path(result["audio_path"])
    audio_data = audio_path.read_bytes()
    audio_path.write_bytes(b"X" + audio_data[1:])

    assert AUDIO_META_PATH not in discover_artifacts(topic_dir)


def test_video_metadata_is_bound_to_script_and_video_bytes(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )
    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])

    result = generate_metadata.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": str(video_path),
        },
        mock=True,
    )
    metadata = json.loads(
        Path(result["metadata_path"]).read_text(encoding="utf-8")
    )

    assert metadata["topic"] == "demo"
    assert len(metadata["script_sha256"]) == 64
    assert len(metadata["video_sha256"]) == 64
    assert METADATA_PATH in discover_artifacts(topic_dir)

    script_path.write_text(
        "Scene two has enough stable narration.",
        encoding="utf-8",
    )
    assert METADATA_PATH not in discover_artifacts(topic_dir)

    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])
    generate_metadata.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": str(video_path),
        },
        mock=True,
    )
    video_path.write_bytes(b"X" + video_path.read_bytes()[1:])

    assert METADATA_PATH not in discover_artifacts(topic_dir)


def test_subtitles_are_bound_to_script_video_and_srt_bytes(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.\nScene two continues it.",
        encoding="utf-8",
    )
    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )

    result = generate_subtitles.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": video["video_path"],
        },
        mock=True,
    )
    subtitles_path = Path(result["subtitles_path"])
    metadata = json.loads(
        Path(result["subtitles_meta_path"]).read_text(encoding="utf-8")
    )

    assert metadata["cue_count"] == 2
    assert "00:00:00,000 --> 00:00:04,000" in subtitles_path.read_text(
        encoding="utf-8"
    )
    assert SUBTITLES_PATH in discover_artifacts(topic_dir)

    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )
    assert SUBTITLES_PATH not in discover_artifacts(topic_dir)

    script_path.write_text(
        "Scene one has enough stable narration.\nScene two continues it.",
        encoding="utf-8",
    )
    generate_subtitles.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": video["video_path"],
        },
        mock=True,
    )
    Path(video["video_path"]).write_bytes(b"X" + Path(video["video_path"]).read_bytes()[1:])
    assert SUBTITLES_PATH not in discover_artifacts(topic_dir)

    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    generate_subtitles.run(
        "demo",
        {
            "script_path": str(script_path),
            "video_path": video["video_path"],
        },
        mock=True,
    )
    subtitles_path.write_text(
        subtitles_path.read_text(encoding="utf-8").replace("Scene two", "Changed"),
        encoding="utf-8",
        newline="\n",
    )
    assert SUBTITLES_PATH not in discover_artifacts(topic_dir)


def test_video_metadata_rejects_incomplete_video_pair_before_writing(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )
    video_path = topic_dir / "video.mp4"
    video_path.write_bytes(b"video")

    with pytest.raises(ValidationError, match="video.json"):
        generate_metadata.run(
            "demo",
            {
                "script_path": str(script_path),
                "video_path": str(video_path),
            },
            mock=True,
        )

    assert not (topic_dir / "metadata.json").exists()


def test_video_artifact_is_bound_to_audio_images_and_video_bytes(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )

    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )

    assert Path(video["video_meta_path"]).is_file()
    assert VIDEO_PATH in discover_artifacts(topic_dir)

    image_path = next(Path(images["images_dir"]).glob("*.png"))
    image_data = image_path.read_bytes()
    image_path.write_bytes(b"X" + image_data[1:])
    assert VIDEO_PATH not in discover_artifacts(topic_dir)

    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    image_manifest_path = Path(images["image_meta_path"])
    image_manifest_path.write_text(
        image_manifest_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )
    assert VIDEO_PATH not in discover_artifacts(topic_dir)

    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    audio_path = Path(audio["audio_path"])
    audio_data = audio_path.read_bytes()
    audio_path.write_bytes(b"X" + audio_data[1:])
    assert VIDEO_PATH not in discover_artifacts(topic_dir)

    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])
    video_data = video_path.read_bytes()
    video_path.write_bytes(b"X" + video_data[1:])
    assert VIDEO_PATH not in discover_artifacts(topic_dir)


def test_mock_video_rejects_incomplete_upstream_sidecars_before_writing(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )
    audio_path = topic_dir / "audio.mp3"
    audio_path.write_bytes(b"audio")
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )

    with pytest.raises(ValidationError, match="audio.json"):
        generate_video.run(
            "demo",
            {
                "audio_path": str(audio_path),
                "images_dir": images["images_dir"],
            },
            mock=True,
        )

    assert not (topic_dir / "video.mp4").exists()
    assert not (topic_dir / "video.json").exists()

    audio_meta_path = topic_dir / "audio.json"
    audio_meta_path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValidationError, match="audio.json missing fields"):
        generate_video.run(
            "demo",
            {
                "audio_path": str(audio_path),
                "audio_meta_path": str(audio_meta_path),
                "images_dir": images["images_dir"],
            },
            mock=True,
        )

    assert not (topic_dir / "video.mp4").exists()
    assert not (topic_dir / "video.json").exists()


def test_mock_shorts_rejects_incomplete_video_pair_before_writing(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    video_path = topic_dir / "video.mp4"
    video_path.write_bytes(b"video")

    with pytest.raises(ValidationError, match="video.json"):
        generate_shorts.run(
            "demo",
            {"video_path": str(video_path)},
            mock=True,
        )

    assert not (topic_dir / "shorts").exists()


def test_shorts_collection_is_bound_to_video_and_manifest(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )
    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
    )
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])

    result = generate_shorts.run(
        "demo",
        {"video_path": str(video_path)},
        mock=True,
    )
    shorts_dir = Path(result["shorts_dir"])

    assert Path(result["shorts_meta_path"]).is_file()
    assert SHORTS_DIR in discover_artifacts(topic_dir)

    video_path.write_bytes(b"X" + video_path.read_bytes()[1:])
    assert SHORTS_DIR not in discover_artifacts(topic_dir)

    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])
    result = generate_shorts.run(
        "demo",
        {"video_path": str(video_path)},
        mock=True,
    )
    short_path = Path(result["shorts"][0])
    short_data = short_path.read_bytes()
    short_path.write_bytes(b"X" + short_data[1:])
    assert SHORTS_DIR not in discover_artifacts(topic_dir)

    generate_shorts.run(
        "demo",
        {"video_path": str(video_path)},
        mock=True,
    )
    (shorts_dir / "extra.mp4").write_bytes(b"extra short bytes")
    assert SHORTS_DIR not in discover_artifacts(topic_dir)


def test_mock_tts_metadata_publish_failure_restores_audio_pair(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one", encoding="utf-8")
    audio_path = topic_dir / "audio.mp3"
    meta_path = topic_dir / "audio.json"
    audio_path.write_bytes(b"previous audio")
    meta_path.write_text('{"state": "previous"}', encoding="utf-8")
    original_replace = Path.replace

    def fail_metadata_publication(path, destination):
        if Path(destination) == meta_path and Path(path).name.endswith(".tmp"):
            raise OSError("metadata publication failed")
        return original_replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail_metadata_publication)

    with pytest.raises(OSError, match="metadata publication failed"):
        tts_generate.run(
            "demo",
            {"script_path": str(script_path)},
            mock=True,
        )

    assert audio_path.read_bytes() == b"previous audio"
    assert json.loads(meta_path.read_text(encoding="utf-8")) == {
        "state": "previous"
    }
    assert not list(topic_dir.glob(".*.tmp"))
    assert not list(topic_dir.glob(".*.backup-*"))


def test_mock_images_follow_configured_pipeline_plan(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one\nScene two", encoding="utf-8")
    images_dir = topic_dir / "images"
    images_dir.mkdir()
    (images_dir / "image_999.png").write_bytes(b"stale")
    config = GenerationConfig.from_dict(
        {"images": {"images_per_scene": 2, "max_images": 10}}
    )

    result = generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
        context={"config": config},
    )

    image_files = sorted(Path(result["images_dir"]).glob("*.png"))
    metadata = json.loads(
        Path(result["image_meta_path"]).read_text(encoding="utf-8")
    )
    assert len(image_files) == 4
    assert not (images_dir / "image_999.png").exists()
    assert result["images_count"] == 4
    assert "metadata_path" not in result
    assert metadata["scene_count"] == 2
    assert metadata["images_per_scene"] == 2
    assert metadata["requested_count"] == 4
    assert len(metadata["files"]) == 4
    assert IMAGES_DIR in discover_artifacts(topic_dir)

    first_image = image_files[0]
    image_data = first_image.read_bytes()
    first_image.write_bytes(b"X" + image_data[1:])
    assert IMAGES_DIR not in discover_artifacts(topic_dir)

    generate_images.run(
        "demo",
        {"script_path": str(script_path)},
        mock=True,
        context={"config": config},
    )
    (images_dir / "extra.png").write_bytes(b"extra image bytes")
    assert IMAGES_DIR not in discover_artifacts(topic_dir)


def test_mock_image_failure_preserves_previous_collection(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one\nScene two", encoding="utf-8")
    images_dir = topic_dir / "images"
    images_dir.mkdir()
    previous_path = images_dir / "previous.png"
    previous_path.write_bytes(b"previous")
    calls = 0

    def fail_second_image(prompt):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise GenerationError("image adapter failed")
        return b"valid-image" * 10

    monkeypatch.setattr(generate_images, "mock_image_gen", fail_second_image)

    with pytest.raises(GenerationError, match="image adapter failed"):
        generate_images.run(
            "demo",
            {"script_path": str(script_path)},
            mock=True,
        )

    assert previous_path.read_bytes() == b"previous"
    assert sorted(path.name for path in images_dir.iterdir()) == ["previous.png"]
    assert not list(topic_dir.glob(".images.publish-*"))
    assert not list(topic_dir.glob(".images.backup-*"))


def test_mock_shorts_failure_preserves_previous_collection(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script_path = topic_dir / "script.txt"
    script_path.write_text("Scene one\nScene two", encoding="utf-8")
    audio = tts_generate.run("demo", {"script_path": str(script_path)}, mock=True)
    images = generate_images.run("demo", {"script_path": str(script_path)}, mock=True)
    video = generate_video.run(
        "demo",
        {"audio_path": audio["audio_path"], "images_dir": images["images_dir"]},
        mock=True,
    )
    video_path = Path(video["video_path"])
    shorts_dir = topic_dir / "shorts"
    shorts_dir.mkdir()
    previous_path = shorts_dir / "previous.mp4"
    previous_path.write_bytes(b"previous")
    original_write = generate_shorts.atomic_write_bytes
    calls = 0

    def fail_second_short(path, data):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("short adapter failed")
        return original_write(path, data)

    monkeypatch.setattr(generate_shorts, "atomic_write_bytes", fail_second_short)

    with pytest.raises(OSError, match="short adapter failed"):
        generate_shorts.run(
            "demo",
            {"video_path": str(video_path)},
            mock=True,
        )

    assert previous_path.read_bytes() == b"previous"
    assert sorted(path.name for path in shorts_dir.iterdir()) == ["previous.mp4"]
    assert not list(topic_dir.glob(".shorts.publish-*"))
    assert not list(topic_dir.glob(".shorts.backup-*"))


def test_markdown_rejects_missing_script_validation_before_writing(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "script.txt").write_text(
        "Scene one has enough stable narration.",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="script_validation.json"):
        generate_markdown.run("demo", mock=True)

    assert not (topic_dir / "script.md").exists()


def test_pdf_rejects_missing_script_validation_before_writing_pair(
    tmp_path,
    monkeypatch,
):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = "Scene one has enough stable narration."
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")
    (topic_dir / "script.md").write_text(
        build_markdown("demo", script),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="script_validation.json"):
        generate_pdf.run("demo", mock=True)

    assert not (topic_dir / "script.pdf").exists()
    assert not (topic_dir / "script.pdf.json").exists()


def test_mock_pdf_does_not_call_real_renderer(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = "Scene one has enough stable narration."
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")
    _write_script_validation(topic_dir)
    (topic_dir / "script.md").write_text(
        build_markdown("demo", script),
        encoding="utf-8",
    )

    def fail_real_renderer(*args, **kwargs):
        raise AssertionError("real PDF renderer must not run in mock mode")

    monkeypatch.setattr(generate_pdf, "generate_pdf", fail_real_renderer)

    result = generate_pdf.run("demo", mock=True)

    assert Path(result["pdf_path"]).read_bytes().startswith(b"%PDF-1.4")
    assert Path(result["pdf_meta_path"]).is_file()
    assert PDF_PATH in discover_artifacts(topic_dir)

    pdf_path = Path(result["pdf_path"])
    pdf_data = pdf_path.read_bytes()
    pdf_path.write_bytes(b"X" + pdf_data[1:])
    assert PDF_PATH not in discover_artifacts(topic_dir)


def test_pdf_rejects_stale_markdown_before_writing_pair(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = "Scene one has enough stable narration."
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")
    _write_script_validation(topic_dir)
    (topic_dir / "script.md").write_text(
        build_markdown("demo", "Different script text."),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="script.md does not match"):
        generate_pdf.run("demo", mock=True)

    assert not (topic_dir / "script.pdf").exists()
    assert not (topic_dir / "script.pdf.json").exists()


def test_etsy_producers_use_passed_artifact_paths(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    canonical_script = topic_dir / "script.txt"
    external_script = tmp_path / "external_script.txt"
    canonical_script.write_text("Canonical script.", encoding="utf-8")
    external_script.write_text("External artifact script.", encoding="utf-8")

    markdown = generate_markdown.run(
        "demo",
        artifacts={"script_path": str(external_script)},
        mock=True,
    )

    markdown_path = Path(markdown["markdown_path"])
    assert "External artifact script." in markdown_path.read_text(encoding="utf-8")
    assert "Canonical script." not in markdown_path.read_text(encoding="utf-8")

    result = generate_pdf.run(
        "demo",
        artifacts={
            "script_path": str(external_script),
            "markdown_path": str(markdown_path),
        },
        mock=True,
    )
    metadata = json.loads(
        Path(result["pdf_meta_path"]).read_text(encoding="utf-8")
    )

    assert result["input_script"] == str(external_script)
    assert result["input_markdown"] == str(markdown_path)
    assert metadata["line_count"] == 1


def test_real_pdf_renderer_publishes_discoverable_pair(tmp_path, monkeypatch):
    pytest.importorskip("fpdf")
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = "Scene one has enough stable narration."
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")
    _write_script_validation(topic_dir)
    (topic_dir / "script.md").write_text(
        build_markdown("demo", script),
        encoding="utf-8",
    )

    result = generate_pdf.run("demo", mock=False)
    metadata = json.loads(
        Path(result["pdf_meta_path"]).read_text(encoding="utf-8")
    )

    assert Path(result["pdf_path"]).read_bytes().startswith(b"%PDF-")
    assert metadata["mock"] is False
    assert PDF_PATH in discover_artifacts(topic_dir)


def test_pdf_publish_failure_restores_previous_pair(tmp_path, monkeypatch):
    output_root = _patch_output_root(tmp_path, monkeypatch)
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = "Scene one has enough stable narration."
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")
    _write_script_validation(topic_dir)
    (topic_dir / "script.md").write_text(
        build_markdown("demo", script),
        encoding="utf-8",
    )
    pdf_path = topic_dir / "script.pdf"
    meta_path = topic_dir / "script.pdf.json"
    pdf_path.write_bytes(b"previous pdf")
    meta_path.write_text('{"state": "previous"}', encoding="utf-8")
    original_replace = Path.replace

    def fail_metadata_publication(path, destination):
        if Path(destination) == meta_path and Path(path).name.endswith(".tmp"):
            raise OSError("pdf metadata publication failed")
        return original_replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail_metadata_publication)

    with pytest.raises(OSError, match="pdf metadata publication failed"):
        generate_pdf.run("demo", mock=True)

    assert pdf_path.read_bytes() == b"previous pdf"
    assert meta_path.read_text(encoding="utf-8") == '{"state": "previous"}'
    assert not list(topic_dir.glob(".script.pdf.*"))
    assert not list(topic_dir.glob(".script.pdf.json.*"))


def _patch_output_root(tmp_path: Path, monkeypatch) -> Path:
    output_root = tmp_path / "output"
    monkeypatch.setattr(tts_generate, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_images, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_video, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_subtitles, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_shorts, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_metadata, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_markdown, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_pdf, "OUTPUT_DIR", output_root)
    return output_root


def _write_script_validation(topic_dir: Path) -> None:
    script_path = topic_dir / "script.txt"
    script = script_path.read_text(encoding="utf-8")
    script_text = script.strip()
    (topic_dir / "script_validation.json").write_text(
        json.dumps(
            {
                "valid": True,
                "script_path": str(script_path),
                "script_sha256": calculate_script_sha256(script_path),
                "char_count": len(script_text),
                "word_count": len(script_text.split()),
                "line_count": len(
                    [line for line in script.splitlines() if line.strip()]
                ),
                "min_script_chars": MIN_SCRIPT_CHARS,
                "mock": True,
                "timestamp": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
