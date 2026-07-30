from types import SimpleNamespace

from core.service import regeneration_service


def test_downstream_regeneration_plan_excludes_producer_step():
    plan = regeneration_service.build_downstream_regeneration_plan(
        "demo",
        "script_path",
        product="text",
    )

    assert plan["producer_step"] == "assemble_script"
    assert plan["start_step"] == "validate_script"
    assert plan["downstream_steps"] == ["validate_script", "fact_check_script"]
    assert "assemble_script" not in plan["clean_steps"]
    assert plan["requires_regeneration"] is True
    assert plan["plan_command_tail"] == [
        "regenerate",
        "downstream",
        "demo",
        "script_path",
        "--product",
        "text",
        "--mock",
        "--plan",
        "--json",
    ]
    assert plan["run_command_tail"] == [
        "regenerate",
        "downstream",
        "demo",
        "script_path",
        "--product",
        "text",
        "--mock",
        "--fail-fast",
    ]


def test_downstream_regeneration_plan_for_outline_rebuilds_later_text_steps():
    plan = regeneration_service.build_downstream_regeneration_plan(
        "demo",
        "outline_path",
        product="text",
    )

    assert plan["producer_step"] == "generate_outline"
    assert plan["start_step"] == "generate_scenes"
    assert plan["downstream_steps"] == [
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
    ]


def test_regenerate_downstream_cleans_only_downstream_steps(monkeypatch):
    cleaned = []
    run_call = {}

    monkeypatch.setattr(
        regeneration_service,
        "_validate_update_preflight",
        lambda *args, **kwargs: {},
    )
    monkeypatch.setattr(
        regeneration_service,
        "_validate_current_artifact",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        regeneration_service,
        "_clean_step_output",
        lambda topic, step: cleaned.append((topic, step)),
    )

    def fake_run(**kwargs):
        run_call.update(kwargs)
        return SimpleNamespace(is_success=lambda: True)

    monkeypatch.setattr(regeneration_service, "_run_pipeline", fake_run)

    result = regeneration_service.regenerate_downstream(
        "demo",
        "script_path",
        mock=True,
        product="text",
    )

    assert result.is_success()
    assert cleaned == [
        ("demo", "validate_script"),
        ("demo", "fact_check_script"),
    ]
    assert run_call["resume_from"] == "validate_script"
    assert run_call["mock"] is True
    assert run_call["product"] == "text"
