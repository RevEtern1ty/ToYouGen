"""Check episode ordering and execution rules for clusters."""

from types import SimpleNamespace

import pytest

from cli.commands import run_commands
from core.application.common.timeout import StepTimeout
from core.application.pipeline_operation import cluster_runner
from core.application.pipeline_operation.cluster_runner import (
    ClusterRunResult,
    ClusterTopicResult,
)
from core.pipeline.result import PipelineResult
from exceptions.validation import ValidationError


def test_empty_cluster_is_controlled_error(monkeypatch):
    monkeypatch.setattr(cluster_runner, "list_topics", lambda: {})

    with pytest.raises(ValidationError, match="No topics found for cluster"):
        cluster_runner.run_cluster("missing", mock=True)


def test_cluster_runs_in_episode_order_and_aggregates_failures(monkeypatch):
    calls = []
    monkeypatch.setattr(
        cluster_runner,
        "list_topics",
        lambda: {
            "third": SimpleNamespace(cluster="series", episode=3),
            "first": SimpleNamespace(cluster="series", episode=1),
            "second": SimpleNamespace(cluster="series", episode=2),
        },
    )

    def fake_run(topic, **kwargs):
        calls.append((topic, kwargs))
        if topic == "third":
            raise ValidationError("provider unavailable")
        result = PipelineResult(topic=topic, mode="MOCK")
        result.outcome = "succeeded" if topic == "first" else "failed"
        return result

    monkeypatch.setattr(cluster_runner, "run", fake_run)

    result = cluster_runner.run_cluster(
        "series",
        mock=True,
        product="text",
        fail_fast=False,
        dry_run=False,
        resume_from="fact_check",
    )

    assert [topic for topic, _ in calls] == ["first", "second", "third"]
    assert [item.success for item in result.topics] == [True, False, False]
    assert result.topics[2].error == "provider unavailable"
    assert not result.is_success()
    assert all(call[1]["resume_from"] == "fact_check" for call in calls)
    assert all(call[1]["fail_fast"] is False for call in calls)


def test_cluster_does_not_swallow_unexpected_errors(monkeypatch):
    monkeypatch.setattr(
        cluster_runner,
        "list_topics",
        lambda: {"demo": SimpleNamespace(cluster="series", episode=1)},
    )
    monkeypatch.setattr(
        cluster_runner,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("crash")),
    )

    with pytest.raises(RuntimeError, match="crash"):
        cluster_runner.run_cluster("series", mock=True)


def test_cluster_stops_after_soft_step_timeout(monkeypatch):
    calls = []
    monkeypatch.setattr(
        cluster_runner,
        "list_topics",
        lambda: {
            "first": SimpleNamespace(cluster="series", episode=1),
            "second": SimpleNamespace(cluster="series", episode=2),
        },
    )

    def timeout_first(topic, **kwargs):
        calls.append(topic)
        raise StepTimeout("slow step")

    monkeypatch.setattr(cluster_runner, "run", timeout_first)

    result = cluster_runner.run_cluster("series", mock=True)

    assert calls == ["first"]
    assert len(result.topics) == 1
    assert result.topics[0].success is False
    assert result.topics[0].error == "slow step"


def test_cluster_cli_returns_nonzero_for_aggregated_failure(monkeypatch):
    batch = ClusterRunResult(
        cluster="series",
        topics=(
            ClusterTopicResult(topic="ok", episode=1, success=True),
            ClusterTopicResult(topic="failed", episode=2, success=False),
        ),
    )
    monkeypatch.setattr(run_commands, "run_cluster", lambda *args, **kwargs: batch)

    assert (
        run_commands.cmd_run_cluster(
            "series",
            True,
            "text",
            fail_fast=None,
            dry_run=False,
            resume_from=None,
        )
        == 2
    )


def test_run_rejects_topic_and_cluster_together(monkeypatch):
    monkeypatch.setattr(
        run_commands,
        "cmd_run_cluster",
        lambda *args, **kwargs: pytest.fail("ambiguous run must not start cluster"),
    )
    args = SimpleNamespace(
        topic="demo",
        cluster="series",
        mock=True,
        product="text",
        fail_fast=None,
        dry_run=False,
        resume_from=None,
    )

    assert run_commands.handle_run(args) == 2
