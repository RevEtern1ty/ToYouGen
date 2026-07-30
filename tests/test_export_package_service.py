import json
from pathlib import Path

from core.service import export_package_service as exports


def write_text_artifacts(topic_dir: Path) -> None:
    topic_dir.mkdir(parents=True, exist_ok=True)
    (topic_dir / "script.txt").write_text("Script body.", encoding="utf-8")
    (topic_dir / "script_validation.json").write_text("{}", encoding="utf-8")
    (topic_dir / "script_fact_report.json").write_text("{}", encoding="utf-8")
    (topic_dir / "claims.json").write_text("[]", encoding="utf-8")


def test_export_text_package_writes_manifest_and_copies_complete_items(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    write_text_artifacts(output_root / "demo")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.build_export_package(
        "demo",
        profile="text",
        destination="exports/demo_text",
    )

    manifest = json.loads(
        (tmp_path / "exports" / "demo_text" / "export_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert report["ok"] is True
    assert report["summary"]["required_complete"] == 4
    assert report["summary"]["required_total"] == 4
    assert manifest["publishable"] is True
    assert manifest["summary"]["required_complete"] == 4
    assert manifest["handoff"]["operator_signoff_required"] is True
    assert manifest["handoff"]["thumbnail_policy"]["mode"] == "not_applicable"
    assert (tmp_path / "exports" / "demo_text" / "PUBLISH_CHECKLIST.md").exists()
    assert (tmp_path / "exports" / "demo_text" / "script.txt").exists()
    assert (tmp_path / "exports" / "demo_text" / "quality" / "claims.json").exists()


def test_youtube_package_reports_missing_required_subtitles(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    write_text_artifacts(topic_dir)
    (topic_dir / "video.mp4").write_bytes(b"video")
    (topic_dir / "metadata.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.build_export_package(
        "demo",
        profile="youtube",
        destination="exports/demo_youtube",
    )

    missing = {item["key"] for item in report["required_missing"]}
    assert report["ok"] is False
    assert report["handoff"]["ready_for_upload"] is False
    assert report["handoff"]["thumbnail_policy"]["mode"] == "manual_required"
    assert "subtitles_path" in missing
    assert (tmp_path / "exports" / "demo_youtube" / "export_manifest.json").exists()
    assert (tmp_path / "exports" / "demo_youtube" / "PUBLISH_CHECKLIST.md").exists()


def test_export_readiness_reports_missing_without_writing_package(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    write_text_artifacts(topic_dir)
    (topic_dir / "video.mp4").write_bytes(b"video")
    (topic_dir / "metadata.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.inspect_export_readiness("demo", profile="youtube")

    missing = {item["key"] for item in report["required_missing"]}
    assert report["ok"] is False
    assert report["publishable"] is False
    assert report["summary"]["required_missing"] == 1
    assert report["summary"]["required_total"] == 6
    assert report["handoff"]["ready_for_upload"] is False
    assert report["handoff"]["thumbnail_policy"]["mode"] == "manual_required"
    assert "subtitles_path" in missing
    assert report["output"] == str(topic_dir)
    assert not (tmp_path / "exports").exists()


def test_export_readiness_reports_missing_output_folder_as_json(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.inspect_export_readiness("demo", profile="text")

    assert report["ok"] is False
    assert report["publishable"] is False
    assert report["output_exists"] is False
    assert report["output_is_directory"] is False
    assert "Topic output folder not found" in report["output_issue"]
    assert report["summary"]["required_missing"] == 4
    assert report["handoff"]["ready_for_upload"] is False
    assert len(report["required_missing"]) == 4
    assert {item["status"] for item in report["items"]} == {"missing"}
    assert not (tmp_path / "exports").exists()


def test_youtube_package_can_be_publishable_when_required_items_exist(
    tmp_path,
    monkeypatch,
):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    write_text_artifacts(topic_dir)
    (topic_dir / "video.mp4").write_bytes(b"video")
    (topic_dir / "metadata.json").write_text("{}", encoding="utf-8")
    (topic_dir / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:04,000\nScript body.\n",
        encoding="utf-8",
        newline="\n",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.build_export_package(
        "demo",
        profile="youtube",
        destination="exports/demo_youtube",
    )

    assert report["ok"] is True
    assert report["publishable"] is True
    assert report["handoff"]["ready_for_upload"] is True
    thumbnail = report["handoff"]["thumbnail_policy"]
    assert thumbnail["mode"] == "manual_required"
    assert thumbnail["status"] == "missing"
    checklist_labels = {item["label"] for item in report["handoff"]["checklist"]}
    assert "Prepare thumbnail" in checklist_labels
    checklist = tmp_path / "exports" / "demo_youtube" / "PUBLISH_CHECKLIST.md"
    assert "Thumbnail Policy" in checklist.read_text(encoding="utf-8")
    assert (
        tmp_path / "exports" / "demo_youtube" / "youtube" / "subtitles.srt"
    ).exists()


def test_youtube_package_copies_attached_thumbnail_and_updates_handoff(
    tmp_path,
    monkeypatch,
):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    write_text_artifacts(topic_dir)
    (topic_dir / "video.mp4").write_bytes(b"video")
    (topic_dir / "metadata.json").write_text("{}", encoding="utf-8")
    (topic_dir / "subtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nLine\n", encoding="utf-8")
    (topic_dir / "thumbnail.jpg").write_bytes(b"jpeg")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(exports, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(exports, "validate_artifact", lambda key, path: None)

    report = exports.build_export_package(
        "demo",
        profile="youtube",
        destination="exports/demo_youtube",
    )

    thumbnail = report["handoff"]["thumbnail_policy"]
    assert thumbnail["mode"] == "artifact"
    assert thumbnail["status"] == "ready"
    assert thumbnail["package_path"] == "youtube/thumbnail.jpg"
    checklist_labels = {item["label"] for item in report["handoff"]["checklist"]}
    assert "Attach packaged thumbnail" in checklist_labels
    assert (
        tmp_path / "exports" / "demo_youtube" / "youtube" / "thumbnail.jpg"
    ).read_bytes() == b"jpeg"
