import pytest

import cli.main as cli_main
import core.application.pipeline_operation.health_pipeline as health_pipeline
import core.service.config_service as config_service
import core.service.inspect_service as inspect_service
import core.service.status_service as status_service
from core.application.common.timeout import StepTimeout
from core.infrastructure.storage.topic_registry import register_topic


@pytest.mark.parametrize("command", ["status", "config", "inspect", "health"])
def test_unknown_query_target_returns_nonzero(
    tmp_path,
    monkeypatch,
    temp_topics_file,
    command,
):
    _patch_query_roots(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.argv", ["toyougen", command, "missing_topic"])

    assert cli_main.main() == 2


def test_health_initialized_topic_is_successful(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    _patch_query_roots(tmp_path, monkeypatch)
    register_topic("demo", title="Demo", status="draft")
    monkeypatch.setattr("sys.argv", ["toyougen", "health", "demo"])

    assert cli_main.main() == 0


def test_inspect_requires_generated_script(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    _patch_query_roots(tmp_path, monkeypatch)
    register_topic("demo", title="Demo", status="approved")
    (tmp_path / "output" / "demo").mkdir(parents=True)
    monkeypatch.setattr("sys.argv", ["toyougen", "inspect", "demo"])

    assert cli_main.main() == 2


def test_status_and_config_succeed_for_available_topic(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    _patch_query_roots(tmp_path, monkeypatch)
    register_topic("demo", title="Demo", status="approved")
    (tmp_path / "data" / "demo").mkdir(parents=True)

    monkeypatch.setattr("sys.argv", ["toyougen", "status", "demo"])
    assert cli_main.main() == 0

    monkeypatch.setattr("sys.argv", ["toyougen", "config", "demo"])
    assert cli_main.main() == 0


def test_step_timeout_returns_controlled_generation_exit_code(monkeypatch):
    messages = []
    monkeypatch.setattr("sys.argv", ["toyougen", "list"])
    monkeypatch.setattr(
        cli_main,
        "handle_command",
        lambda args: (_ for _ in ()).throw(StepTimeout("slow step")),
    )
    monkeypatch.setattr(cli_main, "log", messages.append)
    monkeypatch.setattr(
        cli_main.traceback,
        "print_exc",
        lambda: pytest.fail("controlled timeout must not print a traceback"),
    )

    assert cli_main.main() == 3
    assert messages == ["Pipeline failed: slow step"]


def _patch_query_roots(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    monkeypatch.setattr(config_service, "DATA_DIR", data_root)
    monkeypatch.setattr(inspect_service, "DATA_DIR", data_root)
    monkeypatch.setattr(inspect_service, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(status_service, "DATA_DIR", data_root)
    monkeypatch.setattr(status_service, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(health_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(health_pipeline, "OUTPUT_DIR", output_root)
