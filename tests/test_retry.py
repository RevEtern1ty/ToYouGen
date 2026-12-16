"""Check retry behavior for transient and terminal errors."""

import pytest

import core.application.common.retry as retry_module
from core.application.common.retry import retry_call


def test_retry_call_retries_until_success(monkeypatch):
    calls = []
    waits = []
    monkeypatch.setattr(retry_module.time, "sleep", waits.append)

    def operation():
        calls.append(len(calls) + 1)
        if len(calls) < 3:
            raise RuntimeError("transient")
        return "done"

    result = retry_call(
        operation,
        retries=3,
        base_delay=0.25,
        backoff_mode="linear",
        step_name="demo",
    )

    assert result == "done"
    assert calls == [1, 2, 3]
    assert waits == [0.25, 0.5]


def test_retry_call_reraises_final_exception(monkeypatch):
    calls = []
    monkeypatch.setattr(retry_module.time, "sleep", lambda delay: None)

    def operation():
        calls.append(len(calls) + 1)
        raise ValueError("persistent")

    with pytest.raises(ValueError, match="persistent"):
        retry_call(operation, retries=2, base_delay=0)

    assert calls == [1, 2]


def test_retry_call_does_not_repeat_non_retryable_error(monkeypatch):
    monkeypatch.setattr(retry_module.time, "sleep", lambda delay: None)
    calls = []

    def operation():
        calls.append(len(calls) + 1)
        raise ValueError("invalid schema")

    with pytest.raises(ValueError, match="invalid schema"):
        retry_call(
            operation,
            retries=3,
            should_retry=lambda error: isinstance(error, ConnectionError),
        )

    assert calls == [1]
