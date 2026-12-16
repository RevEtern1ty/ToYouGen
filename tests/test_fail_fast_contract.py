"""Check where pipeline execution stops after a failed step."""

import json

import pytest

import core.pipeline.pipeline as pipeline
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.registry.step_registry import StepDefinition
from exceptions.generation import GenerationError


def test_configured_no_fail_fast_continues_eligible_steps(tmp_path, monkeypatch):
    calls = []
    status_updates = []
    _patch_pipeline(
        tmp_path,
        monkeypatch,
        configured_fail_fast=False,
        calls=calls,
        status_updates=status_updates,
    )

    result = pipeline.run("demo", mock=True, product="text")

    assert calls == ["failing", "successful"]
    assert result.fail_fast is False
    assert [step.success for step in result.steps] == [False, False, True]
    assert result.steps[1].message == "controlled error"
    assert "missing required artifacts" in result.steps[1].error
    assert status_updates == [("demo", "processing"), ("demo", "error")]
    saved = json.loads(
        (tmp_path / "output" / "demo" / "pipeline_result.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["fail_fast"] is False


def test_explicit_fail_fast_overrides_config_and_stops(tmp_path, monkeypatch):
    calls = []
    status_updates = []
    _patch_pipeline(
        tmp_path,
        monkeypatch,
        configured_fail_fast=False,
        calls=calls,
        status_updates=status_updates,
    )

    with pytest.raises(GenerationError, match="planned failure"):
        pipeline.run("demo", mock=True, product="text", fail_fast=True)

    assert calls == ["failing"]
    assert status_updates == [("demo", "processing"), ("demo", "error")]
    saved = json.loads(
        (tmp_path / "output" / "demo" / "pipeline_result.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["success"] is False
    assert saved["fail_fast"] is True
    assert saved["steps"][0]["error"] == "planned failure"


def test_explicit_no_fail_fast_overrides_true_config(tmp_path, monkeypatch):
    calls = []
    _patch_pipeline(
        tmp_path,
        monkeypatch,
        configured_fail_fast=True,
        calls=calls,
        status_updates=[],
    )

    result = pipeline.run("demo", mock=True, product="text", fail_fast=False)

    assert calls == ["failing", "successful"]
    assert result.fail_fast is False
    assert [step.success for step in result.steps] == [False, False, True]


def test_pipeline_config_rejects_non_boolean_fail_fast():
    with pytest.raises(ValueError, match="pipeline.fail_fast must be a boolean"):
        GenerationConfig.from_dict({"pipeline": {"fail_fast": "false"}})


def _patch_pipeline(
    tmp_path,
    monkeypatch,
    *,
    configured_fail_fast: bool,
    calls: list[str],
    status_updates: list[tuple[str, str]],
) -> None:
    config = GenerationConfig.from_dict(
        {
            "pipeline": {
                "retry_count": 1,
                "step_timeout_sec": 5,
                "fail_fast": configured_fail_fast,
            }
        }
    )

    def failing_step():
        calls.append("failing")
        raise GenerationError("planned failure")

    def successful_step():
        calls.append("successful")
        return {}

    steps = [
        StepDefinition(name="failing", fn=failing_step),
        StepDefinition(
            name="blocked",
            fn=lambda: calls.append("blocked"),
            requires=["missing_artifact"],
        ),
        StepDefinition(name="successful", fn=successful_step),
    ]
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(pipeline, "build_pipeline_steps", lambda product: steps)
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_dir: config,
    )
    monkeypatch.setattr(pipeline, "discover_artifacts", lambda topic_dir: {})
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
