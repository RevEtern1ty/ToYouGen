"""Check that clients use the same effective configuration."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import core.application.pipeline_operation.health_pipeline as health_pipeline
import core.application.config.generation_config_loader as config_loader
import core.pipeline.pipeline as pipeline
import core.service.inspect_service as inspect_service
import core.service.status_service as status_service
from core.application.config.generation_config_loader import APP_CONFIG_PATH
from core.domain.config.generation_config import GenerationConfig
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.script_fact_check.models import (
    FACT_REPORT_SCHEMA_VERSION,
    MATCHER_VERSION,
)
from exceptions.validation import ValidationError


def test_app_config_uses_only_canonical_text_provider_section():
    app_config = yaml.safe_load(APP_CONFIG_PATH.read_text(encoding="utf-8"))
    config = GenerationConfig.from_dict(app_config)

    assert "text" not in app_config
    assert config.script.generation.provider == "mock"
    assert not hasattr(config, "text")


def test_legacy_text_config_is_rejected_with_migration_path():
    with pytest.raises(ValueError, match="move text provider settings"):
        GenerationConfig.from_dict({"text": {"provider": "local_llm"}})


def test_unknown_top_level_config_section_is_rejected():
    with pytest.raises(ValueError, match="Unknown generation config sections: output"):
        GenerationConfig.from_dict({"output": {"directory": "build"}})


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"images": {"workers": True}}, "images.workers must be an integer"),
        (
            {"pipeline": {"step_timeout_sec": "120"}},
            "pipeline.step_timeout_sec must be an integer",
        ),
        ({"tts": []}, "tts must be a mapping"),
        ({"video": {"codec": "h264"}}, "Unknown video fields: codec"),
        (
            {"script": {"generation": {"timeout_sec": False}}},
            "script.generation.timeout_sec must be a number",
        ),
        (
            {"metadata": {"enabled": "yes"}},
            "metadata.enabled must be a boolean",
        ),
    ],
)
def test_config_rejects_invalid_nested_types_and_fields(data, message):
    with pytest.raises(ValueError, match=message):
        GenerationConfig.from_dict(data)


def test_config_accepts_zero_generation_temperature():
    config = GenerationConfig.from_dict(
        {"script": {"generation": {"temperature": 0}}}
    )

    assert config.script.generation.temperature == 0


def test_config_loader_wraps_invalid_topic_override(tmp_path, monkeypatch):
    topic_dir = tmp_path / "data" / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text(
        "images:\n  workers: true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(config_loader, "LOCAL_APP_CONFIG_PATH", tmp_path / "missing.yaml")

    with pytest.raises(
        ValidationError,
        match="images.workers must be an integer",
    ):
        config_loader.load_generation_config(topic_dir)


def test_legacy_global_config_entrypoints_are_removed():
    repository_root = APP_CONFIG_PATH.parents[2]

    assert not (repository_root / "config.yaml").exists()
    assert not (repository_root / "core" / "config" / "app_config_loader.py").exists()


def test_resume_plan_uses_data_topic_config(tmp_path, monkeypatch):
    data_root, output_root = _topic_roots(tmp_path)
    _write_topic_config(data_root, "demo", images_per_scene=7)
    _write_script(output_root, "demo", scene_count=2)

    monkeypatch.setattr(pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)

    result = pipeline.run(
        "demo",
        mock=True,
        product="video",
        dry_run=True,
    )

    assert result.get_context("config").images.images_per_scene == 7
    assert result.get_context("pipeline_plan")["total_images"] == 14


def test_health_and_status_use_data_topic_config(tmp_path, monkeypatch):
    data_root, output_root = _topic_roots(tmp_path)
    _write_topic_config(data_root, "demo", images_per_scene=6)
    _write_script(output_root, "demo", scene_count=3)
    _write_fact_report(output_root, "demo")
    _write_pipeline_result(output_root, "demo", product="video")

    monkeypatch.setattr(health_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(health_pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(status_service, "DATA_DIR", data_root)
    monkeypatch.setattr(status_service, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(
        status_service,
        "list_topics",
        lambda: {"demo": SimpleNamespace(status="ready")},
    )

    health = health_pipeline.build_health_report("demo")
    status = status_service.get_topic_status("demo")

    assert health["plan"]["total_images"] == 18
    assert status["plan"]["total_images"] == 18
    assert health["product"] == "video"
    assert status["product"] == "video"
    summary = health["artifacts"]["fact_check_summary"]
    assert summary["schema_version"] == FACT_REPORT_SCHEMA_VERSION
    assert summary["status"] == "passed"
    assert summary["script_sha256"] == calculate_script_sha256(
        output_root / "demo" / "script.txt"
    )
    assert summary["supported"] == 1
    assert summary["insufficient"] == 0
    assert summary["contradicted"] == 0
    assert summary["matcher_version"] == MATCHER_VERSION
    assert summary["freshness_status"] == "current"
    assert status["fact_check"] == summary


def test_inspect_uses_data_config_and_typed_fields(tmp_path, monkeypatch, capsys):
    data_root, output_root = _topic_roots(tmp_path)
    _write_topic_config(
        data_root,
        "demo",
        images_per_scene=5,
        image_workers=3,
        tts_workers=4,
    )
    _write_script(output_root, "demo", scene_count=2)

    monkeypatch.setattr(inspect_service, "DATA_DIR", data_root)
    monkeypatch.setattr(inspect_service, "OUTPUT_DIR", output_root)

    inspect_service.inspect_topic("demo")

    output = capsys.readouterr().out
    assert "images_per_scene: 5" in output
    assert "image_workers: 3" in output
    assert "tts_workers: 4" in output
    assert "Images:" not in output


def _topic_roots(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "data", tmp_path / "output"


def _write_topic_config(
    data_root: Path,
    topic: str,
    *,
    images_per_scene: int,
    image_workers: int = 2,
    tts_workers: int = 2,
) -> None:
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text(
        "\n".join(
            [
                "images:",
                f"  images_per_scene: {images_per_scene}",
                f"  workers: {image_workers}",
                "  max_images: 100",
                "tts:",
                f"  workers: {tts_workers}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _write_script(output_root: Path, topic: str, *, scene_count: int) -> None:
    topic_dir = output_root / topic
    topic_dir.mkdir(parents=True)
    script = "\n".join(f"Scene {index}: content" for index in range(1, scene_count + 1))
    (topic_dir / "script.txt").write_text(script, encoding="utf-8")


def _write_fact_report(output_root: Path, topic: str) -> None:
    topic_dir = output_root / topic
    claim = {
        "id": "claim_001",
        "text": "A supported claim.",
        "reason": "Contains a factual statement.",
        "priority": "medium",
        "search_query": "A supported claim",
        "detected_entities": [],
        "detected_numbers": [],
        "detected_dates": [],
        "claim_class": "factual",
        "language": "en",
        "language_confidence": 1.0,
    }
    (topic_dir / "claims.json").write_text(
        json.dumps([claim]),
        encoding="utf-8",
    )
    (topic_dir / "script_fact_report.json").write_text(
        json.dumps(
            {
                "schema_version": FACT_REPORT_SCHEMA_VERSION,
                "status": "passed",
                "topic": topic,
                "script_sha256": calculate_script_sha256(
                    topic_dir / "script.txt"
                ),
                "verification_scope": "offline_local_sources",
                "internet_verification_performed": False,
                "evidence_count": 2,
                "evidence_source_types": ["context", "facts_yaml"],
                "claims_checked": 1,
                "supported": 1,
                "insufficient": 0,
                "contradicted": 0,
                "not_checkable": 0,
                "results": [
                    {
                        "claim_id": claim["id"],
                        "claim": claim["text"],
                        "verdict": "supported",
                        "confidence": 0.8,
                        "evidence": [
                            {
                                "source_id": "context:1",
                                "source_type": "context",
                                "title": "context.txt #1",
                                "path": None,
                                "snippet": claim["text"],
                                "score": 0.8,
                            }
                        ],
                        "reason": "Supported by local evidence.",
                        "support_type": "direct",
                        "contradiction_state": "none",
                        "claim_language": "en",
                        "matcher_version": MATCHER_VERSION,
                        "evidence_matches": [
                            {
                                "evidence": {
                                    "source_id": "context:1",
                                    "source_type": "context",
                                    "title": "context.txt #1",
                                    "path": None,
                                    "snippet": claim["text"],
                                    "score": 0.8,
                                },
                                "source_span": {
                                    "source_id": "context:1",
                                    "start_char": 0,
                                    "end_char": len(claim["text"]),
                                    "text": claim["text"],
                                },
                                "coverage": {
                                    "claim_token_count": 2,
                                    "source_token_count": 2,
                                    "overlap_token_count": 2,
                                    "meaningful_token_coverage": 1.0,
                                    "source_span_coverage": 1.0,
                                    "shared_meaningful_tokens": [
                                        "claim",
                                        "supported",
                                    ],
                                },
                                "support_score": 0.8,
                                "contradiction_signals": [],
                            }
                        ],
                        "confidence_components": {
                            "meaningful_token_coverage": 1.0,
                            "source_span_coverage": 1.0,
                            "support_score": 0.8,
                        },
                    }
                ],
                "warnings": [],
                "errors": [],
                "limitations": ["Offline sources only."],
                "blockers": [],
                "matcher_version": MATCHER_VERSION,
                "tokenizer_version": "unicode-words/2",
                "language": "en",
                "extraction_metrics": {"suspicious": False},
                "freshness_status": "current",
                "artifact_kind": "final_script",
                "artifact_id": "final_script",
                "revision_id": None,
                "content_sha256": calculate_script_sha256(
                    topic_dir / "script.txt"
                ),
            }
        ),
        encoding="utf-8",
    )


def _write_pipeline_result(output_root: Path, topic: str, *, product: str) -> None:
    topic_dir = output_root / topic
    (topic_dir / "pipeline_result.json").write_text(
        json.dumps({"product": product}),
        encoding="utf-8",
    )
