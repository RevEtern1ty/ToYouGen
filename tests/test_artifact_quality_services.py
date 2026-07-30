import json

from core.service.artifact_service import build_artifact_inventory, build_artifact_tree
from core.service.quality_service import build_quality_report


def test_artifact_tree_exposes_product_contract():
    report = build_artifact_tree(product="etsy")

    step_names = [step["name"] for step in report["steps"]]
    assert "generate_markdown" in step_names
    assert "generate_pdf" in step_names
    assert any(
        produced["key"] == "script_path"
        for step in report["steps"]
        for produced in step["produces"]
    )


def test_artifact_inventory_is_scoped_to_selected_product(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    (output_root / "demo").mkdir(parents=True)
    monkeypatch.setattr("core.service.artifact_service.OUTPUT_DIR", output_root)

    report = build_artifact_inventory("demo", product="text")
    keys = {artifact["key"] for artifact in report["artifacts"]}

    assert "script_path" in keys
    assert "pdf_path" not in keys
    assert "video_path" not in keys


def test_quality_report_marks_missing_artifacts(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    (output_root / "demo").mkdir(parents=True)
    monkeypatch.setattr("core.service.quality_service.OUTPUT_DIR", output_root)

    report = build_quality_report("demo")

    assert report["passed"] is False
    assert report["strict_passed"] is False
    assert report["script"]["status"] == "missing"
    assert report["script_validation"]["status"] == "missing"
    assert report["fact_report"]["status"] == "missing"


def test_quality_report_detects_stale_fact_report_data(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "script.txt").write_text(
        "Scene 1: Test\nThis is a long enough script body for validation.",
        encoding="utf-8",
    )
    (topic_dir / "script_validation.json").write_text(
        json.dumps({"script_sha256": "0" * 64}),
        encoding="utf-8",
    )
    (topic_dir / "script_fact_report.json").write_text(
        json.dumps({"status": "passed", "script_sha256": "0" * 64}),
        encoding="utf-8",
    )
    monkeypatch.setattr("core.service.quality_service.OUTPUT_DIR", output_root)

    report = build_quality_report("demo")

    assert report["passed"] is False
    assert report["script"]["status"] in {"complete", "incomplete"}
    assert report["script_validation"]["matches_current_script"] is False
    assert report["fact_report"]["matches_current_script"] is False
