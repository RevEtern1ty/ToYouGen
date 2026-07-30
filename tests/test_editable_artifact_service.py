from pathlib import Path

import pytest

from core.service import editable_artifact_service as editable
from exceptions.validation import ValidationError


def test_editable_artifact_publish_flow(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(editable, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(editable, "OUTPUT_DIR", tmp_path / "output")
    source = tmp_path / "source_script.txt"
    source.write_text("Approved edited script body.", encoding="utf-8")

    imported = editable.import_editable_artifact(
        "demo",
        "script_path",
        "draft",
        "source_script.txt",
    )
    approved = editable.approve_editable_artifact("demo", "script_path")
    diff = editable.build_editable_artifact_diff(
        "demo",
        "script_path",
        "draft",
        "approved",
    )
    published = editable.publish_editable_artifact("demo", "script_path", "approved")

    output_script = tmp_path / "output" / "demo" / "script.txt"
    assert Path(imported["path"]).read_text(encoding="utf-8") == "Approved edited script body."
    assert Path(approved["path"]).read_text(encoding="utf-8") == "Approved edited script body."
    assert diff["different"] is False
    assert output_script.read_text(encoding="utf-8") == "Approved edited script body."
    assert published["path"] == str(output_script)
    assert published["downstream_regeneration"]["product"] == "text"
    assert published["downstream_regeneration"]["producer_step"] == "assemble_script"
    assert published["downstream_regeneration"]["start_step"] == "validate_script"
    assert published["downstream_regeneration"]["requires_regeneration"] is True
    assert published["downstream_regeneration"]["plan_command_tail"] == [
        "regenerate",
        "downstream",
        "demo",
        "script_path",
        "--product",
        "text",
        "--mock",
        "--plan",
        "--json",
    ]


def test_editable_artifact_diff_reports_changes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(editable, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(editable, "OUTPUT_DIR", tmp_path / "output")
    draft = tmp_path / "draft.txt"
    approved = tmp_path / "approved.txt"
    draft.write_text("Draft script body.", encoding="utf-8")
    approved.write_text("Approved script body.", encoding="utf-8")
    editable.import_editable_artifact("demo", "script_path", "draft", "draft.txt")
    editable.import_editable_artifact("demo", "script_path", "approved", "approved.txt")

    diff = editable.build_editable_artifact_diff(
        "demo",
        "script_path",
        "draft",
        "approved",
    )

    assert diff["different"] is True
    assert "-Draft script body." in diff["diff"]
    assert "+Approved script body." in diff["diff"]


def test_editable_artifact_revision_history_and_restore(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(editable, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(editable, "OUTPUT_DIR", tmp_path / "output")
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("First approved script body.", encoding="utf-8")
    second.write_text("Second approved script body.", encoding="utf-8")

    first_import = editable.import_editable_artifact(
        "demo",
        "script_path",
        "draft",
        "first.txt",
    )
    editable.import_editable_artifact("demo", "script_path", "draft", "second.txt")

    history = editable.list_editable_artifact_revisions("demo", "script_path")
    revision_ids = {revision["revision_id"] for revision in history["revisions"]}
    assert first_import["revision"]["revision_id"] in revision_ids

    restored = editable.restore_editable_artifact_revision(
        "demo",
        "script_path",
        first_import["revision"]["revision_id"],
        "approved",
    )

    assert Path(restored["path"]).read_text(encoding="utf-8") == "First approved script body."
    assert restored["restored_from"] == first_import["revision"]["revision_id"]
    restored_history = editable.list_editable_artifact_revisions("demo", "script_path")
    assert restored_history["revisions"][0]["event"] == "restore"
    assert (
        restored_history["revisions"][0]["restored_from"]
        == first_import["revision"]["revision_id"]
    )


def test_editable_artifact_publishes_structured_artifact_and_selected_mirror(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(editable, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(editable, "OUTPUT_DIR", tmp_path / "output")
    outline = tmp_path / "outline.json"
    outline.write_text(
        """
{
  "topic": "demo",
  "title": "Demo outline",
  "language": "en",
  "target_duration_sec": 120,
  "style": "documentary",
  "sections": [
    {
      "id": "section_001",
      "title": "Opening",
      "purpose": "Introduce the topic.",
      "key_points": ["Stable point"],
      "estimated_duration_sec": 120
    }
  ]
}
""".strip(),
        encoding="utf-8",
    )

    editable.import_editable_artifact("demo", "outline_path", "approved", "outline.json")
    published = editable.publish_editable_artifact("demo", "outline_path", "approved")

    top_level = tmp_path / "output" / "demo" / "outline.json"
    selected = tmp_path / "output" / "demo" / "text_generation" / "outline_selected.json"
    assert top_level.read_text(encoding="utf-8") == outline.read_text(encoding="utf-8")
    assert selected.read_text(encoding="utf-8") == outline.read_text(encoding="utf-8")
    assert str(selected) in published["published_paths"]


def test_editable_artifact_rejects_unsupported_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(editable, "DATA_DIR", tmp_path / "data")

    with pytest.raises(ValidationError):
        editable.editable_artifact_path("demo", "video_path", "draft")
