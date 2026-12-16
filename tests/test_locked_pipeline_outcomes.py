"""Check how protected outputs affect pipeline decisions."""

import pytest

import core.pipeline.pipeline as pipeline
from core.pipeline.registry.step_registry import StepDefinition
from core.pipeline.result import PipelineResult
from exceptions.validation import ValidationError


def test_locked_step_without_complete_outputs_fails(monkeypatch):
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: True)
    result = PipelineResult(topic="demo", mode="MOCK")
    step = StepDefinition(
        name="assemble_script",
        fn=lambda: (_ for _ in ()).throw(AssertionError("must not run")),
        produces=["script_path"],
    )

    pipeline.run_step(
        step,
        topic="demo",
        mock=True,
        fail_fast=False,
        result=result,
    )

    assert result.steps[0].success is False
    assert result.steps[0].message == "locked outputs incomplete"
    assert "script_path" in result.steps[0].error


def test_locked_step_with_complete_outputs_is_successful(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: True)
    script_path = tmp_path / "script.txt"
    script_path.write_text(
        "Scene 1: Complete narration for a locked artifact.",
        encoding="utf-8",
    )
    result = PipelineResult(topic="demo", mode="MOCK")
    result.artifacts["script_path"] = str(script_path)
    step = StepDefinition(
        name="assemble_script",
        fn=lambda: (_ for _ in ()).throw(AssertionError("must not run")),
        produces=["script_path"],
    )

    pipeline.run_step(
        step,
        topic="demo",
        mock=True,
        fail_fast=True,
        result=result,
    )

    assert result.steps[0].success is True
    assert result.steps[0].message == "locked"
    assert result.steps[0].artifacts == {"script_path": str(script_path)}


def test_locked_step_missing_output_respects_fail_fast(monkeypatch):
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: True)
    result = PipelineResult(topic="demo", mode="MOCK")
    step = StepDefinition(
        name="assemble_script",
        fn=lambda: {},
        produces=["script_path"],
    )

    with pytest.raises(ValidationError, match="missing output"):
        pipeline.run_step(
            step,
            topic="demo",
            mock=True,
            fail_fast=True,
            result=result,
        )

    assert result.steps[0].success is False
