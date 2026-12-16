"""Reject invalid topic paths before reading project data."""

import pytest

import cli.main as cli_main
import core.application.pipeline_operation.health_pipeline as health_pipeline
import core.service.config_service as config_service
import core.service.inspect_service as inspect_service
import core.service.status_service as status_service
from exceptions.validation import ValidationError


@pytest.mark.parametrize("topic", ["../outside", "..\\outside", "/absolute", "C:\\temp"])
def test_status_rejects_unsafe_topic_before_registry_read(monkeypatch, topic):
    monkeypatch.setattr(
        status_service,
        "list_topics",
        lambda: pytest.fail("unsafe topic must fail before registry read"),
    )

    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        status_service.get_topic_status(topic)


@pytest.mark.parametrize("topic", ["../outside", "..\\outside", "/absolute", "C:\\temp"])
def test_config_rejects_unsafe_topic_before_config_read(monkeypatch, topic):
    monkeypatch.setattr(
        config_service,
        "load_generation_config",
        lambda path: pytest.fail("unsafe topic must fail before config read"),
    )

    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        config_service.get_effective_config(topic)


@pytest.mark.parametrize("topic", ["../outside", "..\\outside", "/absolute", "C:\\temp"])
def test_inspect_and_health_reject_unsafe_topic(topic):
    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        inspect_service.inspect_topic(topic)
    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        health_pipeline.build_health_report(topic)


@pytest.mark.parametrize("command", ["status", "config", "inspect", "health"])
def test_cli_returns_controlled_error_for_unsafe_query(monkeypatch, command):
    monkeypatch.setattr("sys.argv", ["toyougen", command, "../outside"])

    assert cli_main.main() == 2
