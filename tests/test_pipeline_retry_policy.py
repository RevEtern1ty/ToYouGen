"""Check retry limits for failed pipeline steps."""

import pytest

import core.application.common.retry as retry_module
import core.pipeline.pipeline as pipeline
from core.application.common.retry import retry_call
from core.application.common.timeout import StepTimeout
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.pipeline import is_retryable_step_error
from core.pipeline.registry.step_registry import StepDefinition
from core.pipeline.result import PipelineResult
from exceptions.generation import GenerationError


def test_pipeline_retries_wrapped_transport_error(monkeypatch):
    monkeypatch.setattr(retry_module.time, "sleep", lambda delay: None)
    calls = []

    def operation():
        calls.append(len(calls) + 1)
        try:
            raise ConnectionError("provider offline")
        except ConnectionError as exc:
            raise GenerationError("structured provider failed") from exc

    with pytest.raises(GenerationError, match="structured provider failed"):
        retry_call(
            operation,
            retries=3,
            should_retry=is_retryable_step_error,
        )

    assert calls == [1, 2, 3]


def test_pipeline_does_not_retry_deterministic_generation_error(monkeypatch):
    monkeypatch.setattr(retry_module.time, "sleep", lambda delay: None)
    calls = []

    def operation():
        calls.append(len(calls) + 1)
        raise GenerationError("generated JSON failed validation")

    with pytest.raises(GenerationError, match="failed validation"):
        retry_call(
            operation,
            retries=3,
            should_retry=is_retryable_step_error,
        )

    assert calls == [1]


def test_pipeline_soft_timeout_is_not_retryable():
    assert not is_retryable_step_error(StepTimeout("slow step"))


def test_run_step_timeout_aborts_without_retry_even_when_fail_fast_is_false(
    monkeypatch,
):
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)
    timeout_calls = []

    def timeout_once(fn, timeout_sec):
        timeout_calls.append(timeout_sec)
        raise StepTimeout("slow step")

    monkeypatch.setattr(pipeline, "run_with_timeout", timeout_once)
    result = PipelineResult(topic="demo", mode="MOCK")
    result.set_context(
        "config",
        GenerationConfig.from_dict(
            {"pipeline": {"retry_count": 3, "step_timeout_sec": 5}}
        ),
    )

    with pytest.raises(StepTimeout, match="slow step"):
        pipeline.run_step(
            StepDefinition(name="slow_step", fn=lambda: {}),
            topic="demo",
            mock=True,
            fail_fast=False,
            result=result,
        )

    assert timeout_calls == [5]
    assert len(result.steps) == 1
    assert result.steps[0].success is False
    assert result.steps[0].message == "step timeout"


@pytest.mark.parametrize(("transport", "expected_calls"), [(False, 1), (True, 3)])
def test_run_step_applies_retry_policy(monkeypatch, transport, expected_calls):
    monkeypatch.setattr(retry_module.time, "sleep", lambda delay: None)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)
    calls = []

    def operation():
        calls.append(len(calls) + 1)
        if transport:
            try:
                raise ConnectionError("provider offline")
            except ConnectionError as exc:
                raise GenerationError("provider failed") from exc
        raise GenerationError("invalid generated schema")

    result = PipelineResult(topic="demo", mode="REAL")
    result.set_context(
        "config",
        GenerationConfig.from_dict(
            {"pipeline": {"retry_count": 3, "step_timeout_sec": 5}}
        ),
    )
    step = StepDefinition(name="provider_step", fn=operation)

    pipeline.run_step(
        step,
        topic="demo",
        mock=False,
        fail_fast=False,
        result=result,
    )

    assert len(calls) == expected_calls
    assert result.steps[0].success is False
