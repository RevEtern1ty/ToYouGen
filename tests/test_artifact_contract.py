import json

from core.application.delete.delete_targets import STEP_DELETE_TARGETS
from core.application.pipeline_operation.clean_pipeline import STEP_CLEAN_TARGETS
from core.pipeline.artifacts import (
    ARTIFACT_TO_STEP,
    MARKDOWN_PATH,
    METADATA_PATH,
    PDF_PATH,
    STEP_ARTIFACT_TARGETS,
    SUBTITLES_PATH,
    THUMBNAIL_PATH,
    get_artifact_spec,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.production.products.etsy.generate_markdown import build_markdown
from core.production.content.script_integrity import (
    calculate_file_sha256,
    calculate_script_sha256,
)
from core.production.content.validate_script import MIN_SCRIPT_CHARS


def test_maintenance_targets_use_shared_artifact_contract():
    assert STEP_CLEAN_TARGETS == STEP_ARTIFACT_TARGETS
    assert STEP_DELETE_TARGETS == STEP_ARTIFACT_TARGETS
    assert "generate_text" not in STEP_ARTIFACT_TARGETS


def test_etsy_artifacts_match_producer_output_names():
    assert get_artifact_spec(MARKDOWN_PATH).path == "script.md"
    assert get_artifact_spec(PDF_PATH).path == "script.pdf"
    assert ARTIFACT_TO_STEP["script.md"] == "generate_markdown"
    assert ARTIFACT_TO_STEP["script.pdf"] == "generate_pdf"
    assert STEP_ARTIFACT_TARGETS["generate_markdown"] == ["script.md"]
    assert STEP_ARTIFACT_TARGETS["generate_pdf"] == [
        "script.pdf",
        "script.pdf.json",
    ]


def test_video_metadata_key_has_single_canonical_owner():
    assert get_artifact_spec(METADATA_PATH).producer == "generate_metadata"
    assert get_artifact_spec(SUBTITLES_PATH).producer == "generate_subtitles"
    assert get_artifact_spec(THUMBNAIL_PATH).producer is None
    assert STEP_ARTIFACT_TARGETS["generate_metadata"] == ["metadata.json"]
    assert STEP_ARTIFACT_TARGETS["generate_video"] == ["video.mp4", "video.json"]
    assert STEP_ARTIFACT_TARGETS["generate_subtitles"] == [
        "subtitles.srt",
        "subtitles.json",
    ]
    assert "thumbnail.jpg" not in ARTIFACT_TO_STEP


def test_discovery_uses_contract_for_etsy_outputs(tmp_path):
    script_path = tmp_path / "script.txt"
    script = "Scene one has enough stable narration."
    script_path.write_text(script, encoding="utf-8")
    (tmp_path / "script.md").write_text(
        build_markdown(tmp_path.name, script),
        encoding="utf-8",
    )
    pdf_path = tmp_path / "script.pdf"
    markdown_path = tmp_path / "script.md"
    pdf_path.write_bytes(b"%PDF-1.4\n")
    (tmp_path / "script.pdf.json").write_text(
        json.dumps(
            {
                "script_sha256": calculate_file_sha256(script_path),
                "markdown_sha256": calculate_file_sha256(markdown_path),
                "pdf_sha256": calculate_file_sha256(pdf_path),
                "size_bytes": pdf_path.stat().st_size,
                "line_count": 1,
                "mock": True,
                "timestamp": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    artifacts = discover_artifacts(tmp_path)

    assert MARKDOWN_PATH not in artifacts
    assert PDF_PATH not in artifacts

    _write_script_validation(tmp_path)

    artifacts = discover_artifacts(tmp_path)

    assert artifacts[MARKDOWN_PATH] == str(tmp_path / "script.md")
    assert artifacts[PDF_PATH] == str(tmp_path / "script.pdf")

    script_path.write_text(
        "Scene two has enough stable narration.",
        encoding="utf-8",
    )
    artifacts = discover_artifacts(tmp_path)

    assert MARKDOWN_PATH not in artifacts
    assert PDF_PATH not in artifacts


def _write_script_validation(topic_dir):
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
