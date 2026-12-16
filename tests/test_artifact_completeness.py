"""Reject incomplete artifact sets when deciding whether to reuse output."""

import json

import pytest
import yaml

import core.production.content.fact_check as fact_check
from core.pipeline.artifacts import (
    CLAIMS_PATH,
    FACTS_PATH,
    IMAGES_DIR,
    OUTLINE_PATH,
    SCENES_PATH,
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_VALIDATION_PATH,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.artifacts.validation import validate_artifact
from core.pipeline.pipeline import should_skip_step
from core.pipeline.registry.step_registry import StepDefinition
from core.pipeline.result import PipelineResult
from core.production.content.script_integrity import (
    calculate_file_sha256,
    calculate_script_sha256,
)
from core.production.content.script_fact_check.models import (
    FACT_REPORT_SCHEMA_VERSION,
    MATCHER_VERSION,
)
from exceptions.validation import ValidationError


def _claim_record(**updates):
    value = {
        "id": "claim_001",
        "text": "A stable claim.",
        "reason": "Contains a factual statement.",
        "priority": "medium",
        "search_query": "A stable claim",
        "detected_entities": [],
        "detected_numbers": [],
        "detected_dates": [],
        "claim_class": "factual",
        "language": "en",
        "language_confidence": 1.0,
    }
    value.update(updates)
    return value


def _fact_result(verdict="supported"):
    evidence = {
        "source_id": "context:1",
        "source_type": "context",
        "title": "context.txt #1",
        "path": None,
        "snippet": "A stable claim.",
        "score": 1.0,
    }
    match = {
        "evidence": dict(evidence),
        "source_span": {
            "source_id": "context:1",
            "start_char": 0,
            "end_char": len("A stable claim."),
            "text": "A stable claim.",
        },
        "coverage": {
            "claim_token_count": 2,
            "source_token_count": 2,
            "overlap_token_count": 2,
            "meaningful_token_coverage": 1.0,
            "source_span_coverage": 1.0,
            "shared_meaningful_tokens": ["claim", "stable"],
        },
        "support_score": 1.0,
        "contradiction_signals": (
            ["test_contradiction"] if verdict == "contradicted" else []
        ),
    }
    return {
        "claim_id": "claim_001",
        "claim": "A stable claim.",
        "verdict": verdict,
        "confidence": 1.0,
        "evidence": [evidence],
        "reason": "Deterministic fixture result.",
        "support_type": (
            "contradicted" if verdict == "contradicted" else "direct"
        ),
        "contradiction_state": (
            "detected" if verdict == "contradicted" else "none"
        ),
        "claim_language": "en",
        "matcher_version": MATCHER_VERSION,
        "evidence_matches": [match],
        "confidence_components": {
            "meaningful_token_coverage": 1.0,
            "source_span_coverage": 1.0,
            "support_score": 1.0,
        },
    }


def _fact_report(script_sha256, *, verdict="supported", status=None):
    counts = {
        "supported": int(verdict == "supported"),
        "insufficient": int(verdict == "insufficient"),
        "contradicted": int(verdict == "contradicted"),
        "not_checkable": int(verdict == "not_checkable"),
    }
    if status is None:
        status = "failed" if verdict == "contradicted" else "passed"
    return {
        "schema_version": FACT_REPORT_SCHEMA_VERSION,
        "status": status,
        "topic": "demo",
        "script_sha256": script_sha256,
        "verification_scope": "offline_local_sources",
        "internet_verification_performed": False,
        "evidence_count": 1,
        "evidence_source_types": ["context"],
        "claims_checked": 1,
        **counts,
        "results": [_fact_result(verdict)],
        "limitations": ["Offline sources only."],
        "warnings": [],
        "errors": [],
        "blockers": [],
        "matcher_version": MATCHER_VERSION,
        "tokenizer_version": "unicode-words/2",
        "language": "en",
        "extraction_metrics": {"suspicious": False},
        "freshness_status": "current",
        "artifact_kind": "final_script",
        "artifact_id": "final_script",
        "revision_id": None,
        "content_sha256": script_sha256,
    }


def test_discovery_ignores_corrupt_scenes_json(tmp_path):
    scenes_path = tmp_path / "scenes.json"
    scenes_path.write_text("{not-json", encoding="utf-8")

    artifacts = discover_artifacts(tmp_path)

    assert SCENES_PATH not in artifacts


def test_outline_discovery_requires_selected_artifact(tmp_path):
    outline = {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Introduce the topic",
                "key_points": ["Context"],
                "estimated_duration_sec": 60,
            }
        ],
    }
    (tmp_path / "outline.json").write_text(
        json.dumps(outline),
        encoding="utf-8",
    )

    artifacts = discover_artifacts(tmp_path)

    assert OUTLINE_PATH not in artifacts

    selected_dir = tmp_path / "text_generation"
    selected_dir.mkdir()
    (selected_dir / "outline_selected.json").write_text(
        json.dumps(outline),
        encoding="utf-8",
    )

    artifacts = discover_artifacts(tmp_path)

    assert artifacts[OUTLINE_PATH] == str(tmp_path / "outline.json")


def test_structured_artifact_type_error_is_controlled_validation_error(tmp_path):
    outline = {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": True,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Introduce the topic",
                "key_points": ["Context"],
                "estimated_duration_sec": 60,
            }
        ],
    }
    outline_path = tmp_path / "outline.json"
    outline_path.write_text(json.dumps(outline), encoding="utf-8")

    with pytest.raises(ValidationError, match="invalid field types"):
        validate_artifact(OUTLINE_PATH, outline_path)


def test_structured_artifact_rejects_unknown_nested_field(tmp_path):
    outline = {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Introduce the topic",
                "key_points": ["Context"],
                "estimated_duration_sec": 60,
                "unsupported": True,
            }
        ],
    }
    outline_path = tmp_path / "outline.json"
    outline_path.write_text(json.dumps(outline), encoding="utf-8")

    with pytest.raises(
        ValidationError,
        match="unknown outline section fields: unsupported",
    ):
        validate_artifact(OUTLINE_PATH, outline_path)


def test_empty_image_file_does_not_complete_directory(tmp_path):
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    image_path = images_dir / "image_001.png"
    image_path.write_bytes(b"")

    artifacts = discover_artifacts(tmp_path)

    assert IMAGES_DIR not in artifacts

    image_path.write_bytes(b"png")

    artifacts = discover_artifacts(tmp_path)

    assert IMAGES_DIR not in artifacts

    script_path = tmp_path / "script.txt"
    script_path.write_text("Stable script for image generation.", encoding="utf-8")
    (images_dir / "image.json").write_text(
        json.dumps(
            {
                "count": 1,
                "scene_count": 1,
                "images_per_scene": 1,
                "requested_count": 1,
                "script_sha256": calculate_file_sha256(script_path),
                "files": [
                    {
                        "name": image_path.name,
                        "size_bytes": image_path.stat().st_size,
                        "sha256": calculate_file_sha256(image_path),
                    }
                ],
                "duration_sec": 0.0,
                "mock": True,
                "timestamp": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    artifacts = discover_artifacts(tmp_path)

    assert artifacts[IMAGES_DIR] == str(images_dir)


def test_should_skip_removes_invalid_artifact_from_store(tmp_path):
    scenes_path = tmp_path / "scenes.json"
    scenes_path.write_text("{not-json", encoding="utf-8")

    result = PipelineResult(topic="demo", mode="MOCK")
    result.artifacts[SCENES_PATH] = str(scenes_path)
    step = StepDefinition(
        name="generate_scenes",
        fn=lambda: {},
        produces=[SCENES_PATH],
    )

    assert not should_skip_step(step, result)
    assert SCENES_PATH not in result.artifacts


def test_facts_artifact_requires_explicit_offline_scope(tmp_path):
    facts_path = tmp_path / "facts.yaml"
    fact = {
        "id": "fact_001",
        "text": "A local statement",
        "verified": True,
        "verification_scope": "external_sources",
        "source_type": "context",
        "source_path": "context.txt",
        "internet_verified": False,
    }
    facts_path.write_text(
        yaml.safe_dump([fact]),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="local_context_only"):
        validate_artifact(FACTS_PATH, facts_path)

    fact["verification_scope"] = "local_context_only"
    facts_path.write_text(yaml.safe_dump([fact]), encoding="utf-8")

    validate_artifact(FACTS_PATH, facts_path)

    facts_path.write_text(yaml.safe_dump([fact, fact]), encoding="utf-8")
    with pytest.raises(ValidationError, match="ids must be unique"):
        validate_artifact(FACTS_PATH, facts_path)

    facts_path.write_text("facts: [unterminated", encoding="utf-8")
    with pytest.raises(ValidationError, match="contains invalid YAML"):
        validate_artifact(FACTS_PATH, facts_path)


def test_fact_extractor_preserves_sentence_boundaries(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "context.txt").write_text(
        "The value was 3.14 units. Was it documented? Yes!",
        encoding="utf-8",
    )
    monkeypatch.setattr(fact_check, "DATA_DIR", data_root)
    monkeypatch.setattr(fact_check, "OUTPUT_DIR", output_root)

    result = fact_check.run("demo", mock=True)
    facts_path = output_root / "demo" / "facts.yaml"
    facts = yaml.safe_load(facts_path.read_text(encoding="utf-8"))

    assert result["facts_count"] == 3
    assert [fact["text"] for fact in facts] == [
        "The value was 3.14 units.",
        "Was it documented?",
        "Yes!",
    ]
    validate_artifact(FACTS_PATH, facts_path)


def test_fact_report_rejects_verdict_count_mismatch(tmp_path):
    report_path = tmp_path / "script_fact_report.json"
    report = _fact_report("0" * 64, verdict="contradicted")
    report["contradicted"] = 0
    report_path.write_text(
        json.dumps(report),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="contradicted count does not match"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)


def test_fact_report_rejects_passed_status_with_contradiction(tmp_path):
    report_path = tmp_path / "script_fact_report.json"
    report = _fact_report(
        "0" * 64,
        verdict="contradicted",
        status="passed",
    )
    report_path.write_text(
        json.dumps(report),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="expected failed, got passed"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)


def test_script_change_invalidates_validation_and_fact_report(tmp_path):
    script_path = tmp_path / "script.txt"
    script_path.write_text("Original script with enough stable words.", encoding="utf-8")
    script_hash = calculate_script_sha256(script_path)
    validation_path = tmp_path / "script_validation.json"
    validation_path.write_text(
        json.dumps(
            {
                "valid": True,
                "script_path": str(script_path),
                "script_sha256": script_hash,
                "char_count": len("Original script with enough stable words."),
                "word_count": 6,
                "line_count": 1,
                "min_script_chars": 20,
                "mock": False,
                "timestamp": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(
        json.dumps([_claim_record()]),
        encoding="utf-8",
    )
    report_path = tmp_path / "script_fact_report.json"
    report_path.write_text(
        json.dumps(_fact_report(script_hash)),
        encoding="utf-8",
    )

    validate_artifact(SCRIPT_VALIDATION_PATH, validation_path)
    validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_validation = json.loads(validation_path.read_text(encoding="utf-8"))
    changed_validation["word_count"] = 999
    validation_path.write_text(json.dumps(changed_validation), encoding="utf-8")

    with pytest.raises(ValidationError, match="word_count does not match"):
        validate_artifact(SCRIPT_VALIDATION_PATH, validation_path)

    changed_validation["word_count"] = 6
    changed_validation["timestamp"] = "2026-01-01T00:00:00"
    validation_path.write_text(json.dumps(changed_validation), encoding="utf-8")

    with pytest.raises(ValidationError, match="timestamp must include timezone"):
        validate_artifact(SCRIPT_VALIDATION_PATH, validation_path)

    changed_validation["timestamp"] = "2026-01-01T00:00:00+00:00"
    validation_path.write_text(json.dumps(changed_validation), encoding="utf-8")

    changed_report = json.loads(report_path.read_text(encoding="utf-8"))
    changed_report["legacy_field"] = True
    report_path.write_text(json.dumps(changed_report), encoding="utf-8")

    with pytest.raises(ValidationError, match="has unknown fields"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_report.pop("legacy_field")
    changed_report["results"][0]["evidence"][0]["score"] = 2
    report_path.write_text(json.dumps(changed_report), encoding="utf-8")

    with pytest.raises(ValidationError, match="evidence score must be between"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_report["results"][0]["evidence"][0]["score"] = 1.0
    changed_report["evidence_source_types"] = ["context", "context"]
    report_path.write_text(json.dumps(changed_report), encoding="utf-8")

    with pytest.raises(ValidationError, match="source_types must be unique"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_report["evidence_source_types"] = ["context"]
    evidence = changed_report["results"][0]["evidence"]
    changed_report["results"][0]["evidence"] = []
    report_path.write_text(json.dumps(changed_report), encoding="utf-8")

    with pytest.raises(ValidationError, match="checked verdict requires evidence"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_report["results"][0]["evidence"] = evidence
    report_path.write_text(json.dumps(changed_report), encoding="utf-8")

    changed_claims = json.loads(claims_path.read_text(encoding="utf-8"))
    changed_claims[0]["text"] = "A changed claim."
    claims_path.write_text(json.dumps(changed_claims), encoding="utf-8")

    with pytest.raises(ValidationError, match="do not match claims.json order"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)

    changed_claims[0]["text"] = "A stable claim."
    claims_path.write_text(json.dumps(changed_claims), encoding="utf-8")

    script_path.write_text("Manually changed script with different words.", encoding="utf-8")

    with pytest.raises(ValidationError, match="does not match current script"):
        validate_artifact(SCRIPT_VALIDATION_PATH, validation_path)
    with pytest.raises(ValidationError, match="does not match current script"):
        validate_artifact(SCRIPT_FACT_REPORT_PATH, report_path)


def test_claims_reject_duplicate_ids(tmp_path):
    claim = _claim_record()
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(json.dumps([claim, claim]), encoding="utf-8")

    with pytest.raises(ValidationError, match="ids must be unique"):
        validate_artifact(CLAIMS_PATH, claims_path)


def test_claims_reject_unknown_fields(tmp_path):
    claim = _claim_record(legacy_field=True)
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(json.dumps([claim]), encoding="utf-8")

    with pytest.raises(ValidationError, match="has unknown fields"):
        validate_artifact(CLAIMS_PATH, claims_path)


def test_claims_reject_unknown_claim_class(tmp_path):
    claim = _claim_record(claim_class="advertisement")
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(json.dumps([claim]), encoding="utf-8")

    with pytest.raises(ValidationError, match="claim_class is invalid"):
        validate_artifact(CLAIMS_PATH, claims_path)
