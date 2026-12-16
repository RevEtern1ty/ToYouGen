"""Check downstream invalidation after edits to pipeline inputs."""

from types import SimpleNamespace

import pytest

from core.application.pipeline_operation import update_pipeline
from core.infrastructure.storage.topic_registry import register_topic
from core.pipeline.dependencies import build_dependency_graph
from exceptions.validation import ValidationError


def test_dependency_graph_uses_text_factory_registry_steps():
    graph = build_dependency_graph("video")

    assert "generate_text" not in graph
    assert graph["generate_outline"] == ["fact_check"]
    assert graph["generate_scenes"] == ["generate_outline"]
    assert graph["generate_scene_scripts"] == ["generate_scenes"]
    assert graph["assemble_script"] == ["generate_scene_scripts"]


def test_etsy_dependency_graph_rebuilds_documents_from_script():
    graph = build_dependency_graph("etsy")

    assert graph["generate_markdown"] == ["validate_script"]
    assert graph["generate_pdf"] == ["generate_markdown"]


def test_update_topic_passes_requested_product_to_run(monkeypatch):
    cleaned = []
    run_call = {}

    def fake_clean(topic: str, step: str) -> None:
        cleaned.append((topic, step))

    def fake_run(**kwargs):
        run_call.update(kwargs)
        return SimpleNamespace(is_success=lambda: True)

    monkeypatch.setattr(update_pipeline, "clean_step_output", fake_clean)
    monkeypatch.setattr(update_pipeline, "run", fake_run)
    monkeypatch.setattr(
        update_pipeline,
        "validate_update_preflight",
        lambda *args, **kwargs: build_dependency_graph(kwargs["product"]),
    )

    update_pipeline.update_topic(
        "demo_topic",
        "generate_markdown",
        mock=True,
        product="etsy",
    )

    assert ("demo_topic", "generate_markdown") in cleaned
    assert ("demo_topic", "generate_pdf") in cleaned
    assert run_call["resume_from"] == "generate_markdown"
    assert run_call["mock"] is True
    assert run_call["product"] == "etsy"


def test_update_rejects_invalid_topic_input_before_cleaning(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    topic_dir = _write_topic_input(data_root, "demo")
    (topic_dir / "context.txt").unlink()
    monkeypatch.setattr(update_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(
        update_pipeline,
        "clean_step_output",
        lambda *args: pytest.fail("invalid input must not clean output"),
    )

    with pytest.raises(ValidationError, match="Missing required file"):
        update_pipeline.update_topic("demo", "fact_check", mock=True)


def test_update_rejects_invalid_config_before_cleaning(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    topic_dir = _write_topic_input(data_root, "demo")
    (topic_dir / "config.yaml").write_text(
        "unknown_section:\n  enabled: true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(update_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(
        update_pipeline,
        "clean_step_output",
        lambda *args: pytest.fail("invalid config must not clean output"),
    )

    with pytest.raises(ValidationError, match="unknown_section"):
        update_pipeline.update_topic("demo", "fact_check", mock=True)


def test_update_rejects_unready_real_provider_before_cleaning(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    data_root = tmp_path / "data"
    _write_topic_input(data_root, "demo", provider="mock")
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr(update_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(
        update_pipeline,
        "clean_step_output",
        lambda *args: pytest.fail("unready provider must not clean output"),
    )

    with pytest.raises(ValidationError, match="Pipeline preflight failed"):
        update_pipeline.update_topic("demo", "fact_check", mock=False)


def test_update_rejects_step_outside_product_before_cleaning(monkeypatch):
    monkeypatch.setattr(
        update_pipeline,
        "clean_step_output",
        lambda *args: pytest.fail("invalid product step must not clean output"),
    )

    with pytest.raises(ValidationError, match="is not part of product 'text'"):
        update_pipeline.update_topic(
            "demo",
            "generate_pdf",
            mock=True,
            product="text",
        )


def _write_topic_input(data_root, topic: str, *, provider: str = "mock"):
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text(
        f"id: {topic}\ntitle: Demo\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text(
        "A documented source sentence.",
        encoding="utf-8",
    )
    (topic_dir / "config.yaml").write_text(
        f"script:\n  generation:\n    provider: {provider}\n",
        encoding="utf-8",
    )
    return topic_dir
