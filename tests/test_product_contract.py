from types import SimpleNamespace

from cli.commands import queue_commands
from cli.parser import build_parser
from core.application.pipeline_operation import auto_resume, cluster_runner
from core.pipeline.registry.products import DEFAULT_PRODUCT, SUPPORTED_PRODUCTS
from core.pipeline.registry.step_registry import (
    build_pipeline_steps,
    pipeline_artifact_keys,
)
from core.pipeline.result import PipelineResult, read_pipeline_product


def test_text_is_default_product_across_cli_commands():
    parser = build_parser()

    assert DEFAULT_PRODUCT == "text"
    assert SUPPORTED_PRODUCTS[0] == DEFAULT_PRODUCT
    assert parser.parse_args(["run", "demo"]).product == DEFAULT_PRODUCT
    assert parser.parse_args(["update", "demo", "--step", "fact_check"]).product == DEFAULT_PRODUCT
    assert parser.parse_args(["update-file", "demo", "--file", "script.txt"]).product == DEFAULT_PRODUCT
    assert parser.parse_args(["queue", "run"]).product == DEFAULT_PRODUCT
    assert parser.parse_args(["inspect", "demo"]).product == DEFAULT_PRODUCT
    assert parser.parse_args(["health", "demo"]).product is None


def test_text_product_contains_only_text_factory_steps():
    assert [step.name for step in build_pipeline_steps("text")] == [
        "validate_topic",
        "fact_check",
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
    ]
    assert "audio_path" not in pipeline_artifact_keys("text")
    assert "video_path" not in pipeline_artifact_keys("text")


def test_video_tts_declares_audio_and_metadata_outputs():
    artifact_keys = pipeline_artifact_keys("video")

    assert "audio_path" in artifact_keys
    assert "audio_meta_path" in artifact_keys
    assert "subtitles_path" in artifact_keys


def test_video_generation_requires_complete_audio_pair():
    steps = {step.name: step for step in build_pipeline_steps("video")}

    assert steps["generate_video"].requires == [
        "audio_path",
        "audio_meta_path",
        "images_dir",
    ]


def test_video_subtitles_depend_on_final_script_and_video():
    steps = {step.name: step for step in build_pipeline_steps("video")}

    assert steps["generate_subtitles"].requires == ["script_path", "video_path"]
    assert steps["generate_subtitles"].depends_on == ["generate_video"]


def test_etsy_documents_require_validated_script():
    steps = {step.name: step for step in build_pipeline_steps("etsy")}

    assert steps["generate_markdown"].requires == [
        "script_path",
        "script_validation_path",
    ]
    assert steps["generate_markdown"].depends_on == ["validate_script"]
    assert steps["generate_pdf"].requires == [
        "script_path",
        "script_validation_path",
        "markdown_path",
    ]


def test_pipeline_result_persists_product(tmp_path):
    result = PipelineResult(topic="demo", mode="MOCK", product="etsy")
    result.save(tmp_path)

    assert read_pipeline_product(tmp_path) == "etsy"


def test_queue_run_propagates_selected_product_and_mode(monkeypatch):
    calls = []
    topics = iter(["demo", None])
    acknowledgements = []
    monkeypatch.setattr(queue_commands, "peek_next", lambda: next(topics))
    monkeypatch.setattr(
        queue_commands,
        "pop_next",
        lambda expected_topic=None: acknowledgements.append(expected_topic),
    )
    monkeypatch.setattr(
        queue_commands,
        "run",
        lambda **kwargs: calls.append(kwargs)
        or SimpleNamespace(is_success=lambda: True, steps=[object()]),
    )

    result = queue_commands.handle_queue(
        SimpleNamespace(queue_cmd="run", mock=True, product="etsy")
    )

    assert result == 0
    assert calls == [
        {
            "topic": "demo",
            "mock": True,
            "fail_fast": True,
            "product": "etsy",
        }
    ]
    assert acknowledgements == ["demo"]


def test_cluster_run_propagates_selected_product_and_mode(monkeypatch):
    calls = []
    monkeypatch.setattr(
        cluster_runner,
        "list_topics",
        lambda: {"demo": SimpleNamespace(cluster="series", episode=1)},
    )
    monkeypatch.setattr(
        cluster_runner,
        "run",
        lambda topic, **kwargs: calls.append((topic, kwargs))
        or SimpleNamespace(is_success=lambda: True),
    )

    result = cluster_runner.run_cluster("series", mock=True, product="video")

    assert result.is_success()
    assert calls == [
        (
            "demo",
            {
                "mock": True,
                "product": "video",
                "fail_fast": None,
                "dry_run": False,
                "resume_from": None,
                "until_step": None,
            },
        )
    ]


def test_auto_resume_uses_requested_product(monkeypatch):
    calls = []
    monkeypatch.setattr(
        auto_resume,
        "build_health_report",
        lambda topic, product=None: calls.append((topic, product))
        or {"steps": [{"name": "generate_video", "status": "missing"}]},
    )

    assert auto_resume.resolve_auto_resume_step("demo", product="video") == "generate_video"
    assert calls == [("demo", "video")]
