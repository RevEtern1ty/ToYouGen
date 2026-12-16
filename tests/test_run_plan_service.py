"""Check pipeline previews, bounded ranges and automatic resume."""

from core.infrastructure.storage.topic_registry import register_topic
from core.service.run_plan_service import build_run_plan, format_run_plan


def test_run_plan_lists_would_run_text_steps(tmp_path, monkeypatch, temp_topics_file):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr("core.service.run_plan_service.DATA_DIR", data_root)
    monkeypatch.setattr("core.service.run_plan_service.OUTPUT_DIR", output_root)

    plan = build_run_plan("demo", mock=True, product="text")

    assert plan["topic"] == "demo"
    assert plan["mode"] == "MOCK"
    assert plan["text_provider"] == "mock"
    assert [step["name"] for step in plan["steps"]][:3] == [
        "validate_topic",
        "fact_check",
        "generate_outline",
    ]
    assert plan["steps"][0]["action"] == "would_run"
    assert all(step["action"] != "blocked" for step in plan["steps"])


def test_run_plan_blocks_resume_when_required_artifacts_are_missing(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr("core.service.run_plan_service.DATA_DIR", data_root)
    monkeypatch.setattr("core.service.run_plan_service.OUTPUT_DIR", output_root)

    plan = build_run_plan(
        "demo",
        mock=True,
        product="text",
        resume_from="generate_scenes",
    )

    assert plan["steps"][0]["name"] == "generate_scenes"
    assert plan["steps"][0]["action"] == "blocked"
    assert "outline_path" in plan["steps"][0]["reason"]


def test_run_plan_supports_inclusive_until_step(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr("core.service.run_plan_service.DATA_DIR", data_root)
    monkeypatch.setattr("core.service.run_plan_service.OUTPUT_DIR", output_root)

    plan = build_run_plan(
        "demo",
        mock=True,
        product="text",
        resume_from="generate_outline",
        until_step="assemble_script",
    )

    assert plan["resume_from"] == "generate_outline"
    assert plan["until_step"] == "assemble_script"
    assert [step["name"] for step in plan["steps"]] == [
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
    ]


def test_format_run_plan_is_human_readable(tmp_path, monkeypatch, temp_topics_file):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr("core.service.run_plan_service.DATA_DIR", data_root)
    monkeypatch.setattr("core.service.run_plan_service.OUTPUT_DIR", output_root)

    lines = format_run_plan(build_run_plan("demo", mock=True, product="text"))

    assert "[PLAN] Pipeline execution plan" in lines
    assert any("validate_topic" in line for line in lines)


def test_cluster_honors_the_selected_range(monkeypatch):
    from types import SimpleNamespace
    from core.application.pipeline_operation import cluster_runner

    seen = []
    monkeypatch.setattr(cluster_runner, "list_topics", lambda: {
        "demo": SimpleNamespace(cluster="group", episode=1),
    })

    def record(topic, **kwargs):
        seen.append((topic, kwargs["resume_from"], kwargs["until_step"]))
        return SimpleNamespace(is_success=lambda: True)

    monkeypatch.setattr(cluster_runner, "run", record)
    result = cluster_runner.run_cluster(
        "group", mock=True, resume_from="generate_outline", until_step="assemble_script",
    )
    assert result.is_success()
    assert seen == [("demo", "generate_outline", "assemble_script")]


def test_complete_auto_resume_has_no_work(tmp_path, monkeypatch, temp_topics_file):
    from core.service import run_plan_service

    (tmp_path / "data" / "demo").mkdir(parents=True)
    register_topic("demo", title="Demo", status="approved")
    monkeypatch.setattr(run_plan_service, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(run_plan_service, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(run_plan_service, "resolve_auto_resume_step", lambda *a, **kw: None)

    plan = build_run_plan("demo", mock=True, product="text", resume_from="auto")

    assert plan["steps"] == []
    assert plan["resume_from"] is None
