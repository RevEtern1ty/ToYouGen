from pathlib import Path

import pytest

from core.pipeline.registry.step_registry import (
    pipeline_step_names,
    pipeline_producer_step_names,
    supported_pipeline_products,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT
from ui.backend.command_builder import (
    build_artifact_command,
    build_config_command,
    build_delete_command,
    build_diagnostic_command,
    build_export_package_command,
    build_job_command,
    build_maintenance_command,
    build_prompt_command,
    build_queue_command,
    build_quality_command,
    build_regenerate_command,
    build_run_command,
    build_topic_command,
    build_topic_package_command,
)
from ui.backend import inline_inputs
from ui.backend.routes import build_command, build_job_snapshot, request_origin_allowed
from ui.backend.contract import build_ui_contract
from ui.backend.validation import ValidationError
from ui.core import command_builder as desktop_commands


def test_ui_contract_uses_pipeline_registry():
    contract = build_ui_contract()

    assert tuple(contract["products"]) == supported_pipeline_products()
    assert contract["products"][0] == DEFAULT_PRODUCT
    assert tuple(contract["run_steps"]) == pipeline_step_names()
    assert contract["run_steps"][0] == "validate_topic"
    assert tuple(contract["delete_steps"]) == pipeline_producer_step_names()
    assert contract["artifact_actions"] == [
        "tree",
        "current",
        "stale",
        "thumbnail",
        "import",
        "approve",
        "diff",
        "publish",
        "history",
        "restore",
    ]
    assert "script_path" in contract["artifact_keys"]
    assert "subtitles_path" in contract["artifact_keys"]
    assert "thumbnail_path" in contract["artifact_keys"]
    assert contract["quality_actions"] == ["report"]
    assert contract["config_actions"] == ["get", "validate", "set"]
    assert contract["prompt_actions"] == ["import", "export", "history", "restore", "validate", "diff"]
    assert contract["prompt_purposes"] == ["outline", "scene_plan", "scene_script"]
    assert contract["topic_package_actions"] == ["export", "backup", "import", "restore"]
    assert contract["export_package_profiles"] == ["text", "youtube"]
    assert contract["job_actions"] == ["list", "status", "logs", "cancel", "retry"]
    assert contract["job_streams"] == ["all", "stdout", "stderr"]
    assert contract["queue_actions"] == ["add", "list", "run", "clear"]
    assert contract["diagnostic_actions"] == ["doctor", "inspect"]
    assert contract["maintenance_actions"] == [
        "clean_step",
        "clean_all",
        "update_step",
        "update_file",
        "lock_step",
        "unlock_step",
        "lock_artifact",
        "unlock_artifact",
        "locks",
    ]
    assert contract["regenerate_actions"] == ["downstream"]
    assert "generate_outline" in contract["delete_steps"]
    assert "generate_scenes" in contract["delete_steps"]
    assert "generate_scene_scripts" in contract["delete_steps"]
    assert "assemble_script" in contract["delete_steps"]
    assert "assemble_script" in contract["run_steps"]
    assert "generate_text" not in contract["delete_steps"]


def test_backend_builders_accept_text_factory_steps():
    command = build_delete_command(
        "step",
        "demo_topic",
        step="generate_outline",
        dry_run=True,
    )

    assert command[-3:] == ["--step", "generate_outline", "--dry-run"]


def test_backend_builders_reject_stale_generate_text_step():
    with pytest.raises(ValidationError):
        build_delete_command(
            "step",
            "demo_topic",
            step="generate_text",
            dry_run=True,
        )


def test_backend_run_products_follow_pipeline_registry():
    command = build_run_command("demo_topic", "dry-run", "etsy")

    assert command[-4:] == ["--dry-run", "--mock", "--product", "etsy"]

    text_command = build_run_command("demo_topic", "mock", DEFAULT_PRODUCT)
    assert text_command[-2:] == ["--product", "text"]

    partial_command = build_run_command(
        "demo_topic",
        "mock",
        DEFAULT_PRODUCT,
        from_step="generate_outline",
        until_step="assemble_script",
    )
    assert partial_command[-4:] == [
        "--from-step",
        "generate_outline",
        "--until-step",
        "assemble_script",
    ]


def test_backend_run_rejects_invalid_step_range():
    with pytest.raises(ValidationError):
        build_run_command(
            "demo_topic",
            "mock",
            DEFAULT_PRODUCT,
            from_step="assemble_script",
            until_step="generate_outline",
        )


def test_backend_artifact_and_quality_commands_match_cli_contract():
    tree = build_artifact_command("tree", product="text", json_output=True)
    current = build_artifact_command(
        "current",
        "demo_topic",
        product="etsy",
        json_output=True,
    )
    history = build_artifact_command(
        "history",
        "demo_topic",
        artifact_key="script_path",
        json_output=True,
    )
    thumbnail = build_artifact_command(
        "thumbnail",
        "demo_topic",
        file_path="data/demo/thumbnail.png",
        json_output=True,
    )
    restore = build_artifact_command(
        "restore",
        "demo_topic",
        artifact_key="script_path",
        revision_id="20260705T101010000000Z_import_draft_abcd1234",
        state="approved",
        json_output=True,
    )
    imported = build_artifact_command(
        "import",
        "demo_topic",
        artifact_key="script_path",
        state="draft",
        file_path="data/demo/source.txt",
        json_output=True,
    )
    approved = build_artifact_command(
        "approve",
        "demo_topic",
        artifact_key="script_path",
        json_output=True,
    )
    diff = build_artifact_command(
        "diff",
        "demo_topic",
        artifact_key="script_path",
        from_source="legacy",
        to_source="approved",
        json_output=True,
    )
    published = build_artifact_command(
        "publish",
        "demo_topic",
        artifact_key="script_path",
        state="approved",
        json_output=True,
    )
    quality = build_quality_command(
        "report",
        "demo_topic",
        json_output=True,
        strict=True,
    )
    config_get = build_config_command(
        "get",
        "demo_topic",
        json_output=True,
    )
    config = build_config_command(
        "validate",
        "demo_topic",
        json_output=True,
    )
    config_set = build_config_command(
        "set",
        "demo_topic",
        key="pipeline.fail_fast",
        value="false",
        json_output=True,
    )
    regenerate = build_regenerate_command(
        "downstream",
        "demo_topic",
        "script_path",
        product="text",
        plan=True,
        json_output=True,
    )
    prompt_history = build_prompt_command(
        "history",
        "demo_topic",
        "outline",
        json_output=True,
    )
    prompt_import = build_prompt_command(
        "import",
        "demo_topic",
        "outline",
        file_path="data/demo/prompts/outline.txt",
        json_output=True,
    )
    prompt_export = build_prompt_command(
        "export",
        "demo_topic",
        "outline",
        file_path="output/prompts/demo_outline.txt",
        json_output=True,
    )
    prompt_restore = build_prompt_command(
        "restore",
        "demo_topic",
        "outline",
        revision_id="20260705T101010000000Z_import_abcd1234",
        json_output=True,
    )
    prompt_validate = build_prompt_command(
        "validate",
        "demo_topic",
        "outline",
        json_output=True,
    )
    prompt_diff = build_prompt_command(
        "diff",
        "demo_topic",
        "outline",
        json_output=True,
    )
    export_package = build_export_package_command(
        "demo_topic",
        directory="output/exports/demo",
        profile="youtube",
        allow_missing=True,
        yes=True,
        json_output=True,
    )
    export_readiness = build_export_package_command(
        "demo_topic",
        package_action="readiness",
        profile="youtube",
        allow_missing=True,
        json_output=True,
    )
    job_list = build_job_command("list", limit=5, json_output=True)
    job_status = build_job_command(
        "status",
        job_id="job-20260712101010-abcdef123456",
        json_output=True,
    )
    job_logs = build_job_command(
        "logs",
        job_id="job-20260712101010-abcdef123456",
        stream="stderr",
        tail=20,
        json_output=True,
    )
    job_cancel = build_job_command(
        "cancel",
        job_id="job-20260712101010-abcdef123456",
        json_output=True,
    )
    job_retry = build_job_command(
        "retry",
        job_id="job-20260712101010-abcdef123456",
        yes=True,
        json_output=True,
    )
    clean_step = build_maintenance_command(
        "clean_step",
        "demo_topic",
        step="generate_outline",
    )
    update_step = build_maintenance_command(
        "update_step",
        "demo_topic",
        step="generate_outline",
        product="text",
    )
    update_file = build_maintenance_command(
        "update_file",
        "demo_topic",
        artifact_key="script_path",
        product="text",
    )
    lock_artifact = build_maintenance_command(
        "lock_artifact",
        "demo_topic",
        artifact_key="script_path",
    )
    queue_add = build_queue_command("add", topic="demo_topic")
    queue_run = build_queue_command("run", product="text")
    doctor = build_diagnostic_command("doctor", json_output=True)
    inspect = build_diagnostic_command("inspect", topic="demo_topic", product="text")

    assert tree[-4:] == ["tree", "--product", "text", "--json"]
    assert current[-5:] == ["current", "demo_topic", "--product", "etsy", "--json"]
    assert thumbnail[-5:] == [
        "thumbnail",
        "demo_topic",
        "--file",
        "data/demo/thumbnail.png",
        "--json",
    ]
    assert history[-4:] == ["history", "demo_topic", "script_path", "--json"]
    assert restore[-5:] == [
        "script_path",
        "20260705T101010000000Z_import_draft_abcd1234",
        "--to",
        "approved",
        "--json",
    ]
    assert imported[-6:] == [
        "script_path",
        "--to",
        "draft",
        "--file",
        "data/demo/source.txt",
        "--json",
    ]
    assert approved[-4:] == ["approve", "demo_topic", "script_path", "--json"]
    assert diff[-6:] == [
        "script_path",
        "--from",
        "legacy",
        "--to",
        "approved",
        "--json",
    ]
    assert published[-6:] == [
        "script_path",
        "--from",
        "approved",
        "--product",
        "text",
        "--json",
    ]
    assert quality[-5:] == ["quality", "report", "demo_topic", "--json", "--strict"]
    assert config_get[-4:] == ["config", "get", "demo_topic", "--json"]
    assert config[-4:] == ["config", "validate", "demo_topic", "--json"]
    assert config_set[-5:] == [
        "set",
        "demo_topic",
        "pipeline.fail_fast",
        "false",
        "--json",
    ]
    assert regenerate[-5:] == ["--product", "text", "--plan", "--json", "--mock"]
    assert prompt_history[-5:] == ["prompt", "history", "demo_topic", "outline", "--json"]
    assert prompt_import[-7:] == [
        "prompt",
        "import",
        "demo_topic",
        "outline",
        "--file",
        "data/demo/prompts/outline.txt",
        "--json",
    ]
    assert prompt_export[-7:] == [
        "prompt",
        "export",
        "demo_topic",
        "outline",
        "--file",
        "output/prompts/demo_outline.txt",
        "--json",
    ]
    assert prompt_restore[-6:] == [
        "prompt",
        "restore",
        "demo_topic",
        "outline",
        "20260705T101010000000Z_import_abcd1234",
        "--json",
    ]
    assert prompt_validate[-5:] == ["prompt", "validate", "demo_topic", "outline", "--json"]
    assert prompt_diff[-5:] == ["prompt", "diff", "demo_topic", "outline", "--json"]
    assert export_package[-5:] == ["--profile", "youtube", "--allow-missing", "--yes", "--json"]
    assert export_readiness[-7:] == [
        "export",
        "readiness",
        "demo_topic",
        "--profile",
        "youtube",
        "--allow-missing",
        "--json",
    ]
    assert job_list[-5:] == ["job", "list", "--limit", "5", "--json"]
    assert job_status[-4:] == ["job", "status", "job-20260712101010-abcdef123456", "--json"]
    assert job_logs[-6:] == [
        "job-20260712101010-abcdef123456",
        "--stream",
        "stderr",
        "--tail",
        "20",
        "--json",
    ]
    assert job_cancel[-4:] == ["job", "cancel", "job-20260712101010-abcdef123456", "--json"]
    assert job_retry[-5:] == [
        "job",
        "retry",
        "job-20260712101010-abcdef123456",
        "--yes",
        "--json",
    ]
    assert clean_step[-3:] == ["demo_topic", "--step", "generate_outline"]
    assert update_step[-6:] == ["demo_topic", "--step", "generate_outline", "--product", "text", "--mock"]
    assert update_file[-6:] == ["demo_topic", "--file", "script_path", "--product", "text", "--mock"]
    assert lock_artifact[-3:] == ["demo_topic", "--artifact", "script_path"]
    assert queue_add[-3:] == ["queue", "add", "demo_topic"]
    assert queue_run[-5:] == ["queue", "run", "--product", "text", "--mock"]
    assert doctor[-3:] == ["cli.main", "doctor", "--json"]
    assert inspect[-5:] == ["cli.main", "inspect", "demo_topic", "--product", "text"]


def test_desktop_command_builder_uses_same_contract():
    assert desktop_commands.PRODUCTS == supported_pipeline_products()
    assert desktop_commands.STEPS == pipeline_producer_step_names()
    assert "generate_text" not in desktop_commands.STEPS


def test_topic_delete_uses_explicit_confirmed_delete_contract():
    desktop = desktop_commands.topic_delete("demo_topic")
    backend = build_delete_command("topic", "demo_topic", yes=True)

    assert desktop.args[-4:] == ["delete", "topic", "demo_topic", "--yes"]
    assert backend[-4:] == ["delete", "topic", "demo_topic", "--yes"]


def test_backend_topic_package_commands_match_cli_contract():
    exported = build_topic_package_command(
        "export",
        topic="demo_topic",
        file_path="output/packages/demo.zip",
        include_output=True,
        json_output=True,
    )
    backup = build_topic_package_command(
        "backup",
        topic="demo_topic",
        directory="output/backups",
        include_output=True,
        json_output=True,
    )
    imported = build_topic_package_command(
        "import",
        file_path="output/packages/demo.zip",
        topic="demo_copy",
        yes=True,
        json_output=True,
    )
    restored = build_topic_package_command(
        "restore",
        file_path="output/packages/demo.zip",
        topic="demo_topic",
        yes=True,
        json_output=True,
    )

    assert exported[-4:] == ["--file", "output/packages/demo.zip", "--include-output", "--json"]
    assert backup[-4:] == ["--dir", "output/backups", "--include-output", "--json"]
    assert imported[-4:] == ["--topic", "demo_copy", "--yes", "--json"]
    assert restored[-4:] == ["--topic", "demo_topic", "--yes", "--json"]


def test_generic_backend_delete_action_is_rejected():
    with pytest.raises(ValidationError):
        build_topic_command("delete", "demo_topic")

    explicit = build_command(
        "delete_explicit",
        {"target": "topic", "topic": "demo_topic", "yes": True},
    )
    assert explicit[-4:] == ["delete", "topic", "demo_topic", "--yes"]

    artifact = build_command(
        "artifact_report",
        {
            "artifactAction": "current",
            "topic": "demo_topic",
            "product": "text",
            "json": True,
        },
    )
    assert artifact[-6:] == ["artifact", "current", "demo_topic", "--product", "text", "--json"]

    artifact_history = build_command(
        "artifact_report",
        {
            "artifactAction": "history",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "json": True,
        },
    )
    assert artifact_history[-4:] == ["history", "demo_topic", "script_path", "--json"]

    artifact_thumbnail = build_command(
        "artifact_report",
        {
            "artifactAction": "thumbnail",
            "topic": "demo_topic",
            "file": "data/demo/thumbnail.png",
            "json": True,
        },
    )
    assert artifact_thumbnail[-5:] == [
        "thumbnail",
        "demo_topic",
        "--file",
        "data/demo/thumbnail.png",
        "--json",
    ]

    artifact_import = build_command(
        "artifact_report",
        {
            "artifactAction": "import",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "state": "draft",
            "file": "data/demo/source.txt",
            "json": True,
        },
    )
    assert artifact_import[-6:] == [
        "script_path",
        "--to",
        "draft",
        "--file",
        "data/demo/source.txt",
        "--json",
    ]

    artifact_diff = build_command(
        "artifact_report",
        {
            "artifactAction": "diff",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "fromSource": "legacy",
            "toSource": "approved",
            "json": True,
        },
    )
    assert artifact_diff[-6:] == [
        "script_path",
        "--from",
        "legacy",
        "--to",
        "approved",
        "--json",
    ]

    artifact_publish = build_command(
        "artifact_report",
        {
            "artifactAction": "publish",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "state": "approved",
            "product": "video",
            "json": True,
        },
    )
    assert artifact_publish[-6:] == [
        "script_path",
        "--from",
        "approved",
        "--product",
        "video",
        "--json",
    ]

    artifact_restore = build_command(
        "artifact_report",
        {
            "artifactAction": "restore",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "revisionId": "20260705T101010000000Z_import_draft_abcd1234",
            "state": "draft",
            "json": True,
        },
    )
    assert artifact_restore[-5:] == [
        "script_path",
        "20260705T101010000000Z_import_draft_abcd1234",
        "--to",
        "draft",
        "--json",
    ]

    quality = build_command(
        "quality_report",
        {"topic": "demo_topic", "json": True, "strict": True},
    )
    assert quality[-5:] == ["quality", "report", "demo_topic", "--json", "--strict"]

    config_get = build_command(
        "config_report",
        {"configAction": "get", "topic": "demo_topic", "json": True},
    )
    assert config_get[-4:] == ["config", "get", "demo_topic", "--json"]

    config = build_command(
        "config_report",
        {"configAction": "validate", "topic": "demo_topic", "json": True},
    )
    assert config[-4:] == ["config", "validate", "demo_topic", "--json"]

    config_set = build_command(
        "config_report",
        {
            "configAction": "set",
            "topic": "demo_topic",
            "key": "pipeline.fail_fast",
            "value": "false",
            "json": True,
        },
    )
    assert config_set[-5:] == [
        "set",
        "demo_topic",
        "pipeline.fail_fast",
        "false",
        "--json",
    ]

    regenerate = build_command(
        "regenerate",
        {
            "regenerateAction": "downstream",
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "product": "text",
            "plan": True,
            "json": True,
        },
    )
    assert regenerate[-5:] == ["--product", "text", "--plan", "--json", "--mock"]

    package = build_command(
        "topic_package",
        {
            "packageAction": "export",
            "topic": "demo_topic",
            "file": "output/packages/demo.zip",
            "includeOutput": True,
            "json": True,
        },
    )
    assert package[-4:] == ["--file", "output/packages/demo.zip", "--include-output", "--json"]

    prompt_validate = build_command(
        "prompt_report",
        {
            "promptAction": "validate",
            "topic": "demo_topic",
            "purpose": "outline",
            "json": True,
        },
    )
    assert prompt_validate[-5:] == ["prompt", "validate", "demo_topic", "outline", "--json"]

    prompt_diff = build_command(
        "prompt_report",
        {
            "promptAction": "diff",
            "topic": "demo_topic",
            "purpose": "outline",
            "json": True,
        },
    )
    assert prompt_diff[-5:] == ["prompt", "diff", "demo_topic", "outline", "--json"]

    prompt_import = build_command(
        "prompt_report",
        {
            "promptAction": "import",
            "topic": "demo_topic",
            "purpose": "outline",
            "file": "data/demo/prompts/outline.txt",
            "json": True,
        },
    )
    assert prompt_import[-7:] == [
        "prompt",
        "import",
        "demo_topic",
        "outline",
        "--file",
        "data/demo/prompts/outline.txt",
        "--json",
    ]

    prompt_export = build_command(
        "prompt_report",
        {
            "promptAction": "export",
            "topic": "demo_topic",
            "purpose": "outline",
            "file": "output/prompts/demo_outline.txt",
            "json": True,
        },
    )
    assert prompt_export[-7:] == [
        "prompt",
        "export",
        "demo_topic",
        "outline",
        "--file",
        "output/prompts/demo_outline.txt",
        "--json",
    ]

    export_package = build_command(
        "export_package",
        {
            "topic": "demo_topic",
            "dir": "output/exports/demo",
            "profile": "youtube",
            "allowMissing": True,
            "yes": True,
            "json": True,
        },
    )
    assert export_package[-5:] == [
        "--profile",
        "youtube",
        "--allow-missing",
        "--yes",
        "--json",
    ]

    export_readiness = build_command(
        "export_package",
        {
            "packageAction": "readiness",
            "topic": "demo_topic",
            "profile": "youtube",
            "allowMissing": True,
            "json": True,
        },
    )
    assert export_readiness[-7:] == [
        "export",
        "readiness",
        "demo_topic",
        "--profile",
        "youtube",
        "--allow-missing",
        "--json",
    ]

    job_list = build_command(
        "job_report",
        {"jobAction": "list", "limit": "5", "json": True},
    )
    assert job_list[-5:] == ["job", "list", "--limit", "5", "--json"]

    job_logs = build_command(
        "job_report",
        {
            "jobAction": "logs",
            "jobId": "job-20260712101010-abcdef123456",
            "stream": "stderr",
            "tail": "20",
            "json": True,
        },
    )
    assert job_logs[-6:] == [
        "job-20260712101010-abcdef123456",
        "--stream",
        "stderr",
        "--tail",
        "20",
        "--json",
    ]

    job_retry = build_command(
        "job_report",
        {
            "jobAction": "retry",
            "jobId": "job-20260712101010-abcdef123456",
            "yes": True,
            "json": True,
        },
    )
    assert job_retry[-5:] == [
        "job",
        "retry",
        "job-20260712101010-abcdef123456",
        "--yes",
        "--json",
    ]

    maintenance = build_command(
        "maintenance",
        {
            "maintenanceAction": "update_step",
            "topic": "demo_topic",
            "step": "generate_outline",
            "product": "text",
            "mock": True,
        },
    )
    assert maintenance[-6:] == ["demo_topic", "--step", "generate_outline", "--product", "text", "--mock"]

    lock_artifact = build_command(
        "maintenance",
        {
            "maintenanceAction": "lock_artifact",
            "topic": "demo_topic",
            "artifactKey": "script_path",
        },
    )
    assert lock_artifact[-3:] == ["demo_topic", "--artifact", "script_path"]

    queue_run = build_command(
        "queue",
        {"queueAction": "run", "product": "text", "mock": True},
    )
    assert queue_run[-5:] == ["queue", "run", "--product", "text", "--mock"]

    doctor = build_command(
        "diagnostic",
        {"diagnosticAction": "doctor", "json": True},
    )
    assert doctor[-3:] == ["cli.main", "doctor", "--json"]

    inspect = build_command(
        "diagnostic",
        {"diagnosticAction": "inspect", "topic": "demo_topic", "product": "text"},
    )
    assert inspect[-5:] == ["cli.main", "inspect", "demo_topic", "--product", "text"]


def test_inline_editor_actions_write_controlled_inputs(monkeypatch):
    monkeypatch.setattr(
        "ui.backend.routes.write_artifact_inline_input",
        lambda topic, key, content: "output/.ui_inputs/demo/artifact.txt",
    )
    monkeypatch.setattr(
        "ui.backend.routes.write_prompt_inline_input",
        lambda topic, purpose, content: "output/.ui_inputs/demo/prompt.txt",
    )

    artifact = build_command(
        "artifact_inline_import",
        {
            "topic": "demo_topic",
            "artifactKey": "script_path",
            "state": "draft",
            "content": "Draft script body.",
        },
    )
    prompt = build_command(
        "prompt_inline_import",
        {
            "topic": "demo_topic",
            "purpose": "outline",
            "content": "Prompt {topic} {context_text} {facts_text}",
        },
    )

    assert artifact[-6:] == [
        "script_path",
        "--to",
        "draft",
        "--file",
        "output/.ui_inputs/demo/artifact.txt",
        "--json",
    ]
    assert prompt[-6:] == [
        "import",
        "demo_topic",
        "outline",
        "--file",
        "output/.ui_inputs/demo/prompt.txt",
        "--json",
    ]


def test_inline_input_writer_stays_under_runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(inline_inputs, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(inline_inputs, "INLINE_INPUT_DIR", tmp_path / "output" / ".ui_inputs")

    relative = inline_inputs.write_prompt_inline_input(
        "demo",
        "outline",
        "Prompt {topic} {context_text} {facts_text}",
    )

    path = tmp_path / relative
    assert relative.startswith("output/.ui_inputs/demo/")
    assert path.read_text(encoding="utf-8") == "Prompt {topic} {context_text} {facts_text}"


def test_ui_post_origin_guard():
    assert request_origin_allowed({"Host": "127.0.0.1:8765"})
    assert request_origin_allowed(
        {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"}
    )
    assert not request_origin_allowed(
        {"Host": "127.0.0.1:8765", "Origin": "http://example.test"}
    )
    assert not request_origin_allowed({"Origin": "http://127.0.0.1:8765"})


def test_job_snapshot_reads_existing_job_logs_without_spawning_command(monkeypatch):
    calls = []

    def fake_job_logs(job_id, *, stream, tail):
        calls.append((job_id, stream, tail))
        return {
            "job": {"id": job_id, "status": "running"},
            "stream": stream,
            "stdout": "one\n",
            "stderr": "",
        }

    monkeypatch.setattr("ui.backend.routes.job_logs", fake_job_logs)

    report = build_job_snapshot(
        {
            "job_id": ["job-20260712101010-abcdef123456"],
            "stream": ["stdout"],
            "tail": ["20"],
        }
    )

    assert report["success"] is True
    assert report["job"]["status"] == "running"
    assert report["stdout"] == "one\n"
    assert calls == [("job-20260712101010-abcdef123456", "stdout", 20)]


def test_desktop_doctor_command_matches_cli_contract():
    assert desktop_commands.environment_doctor().args[-1] == "doctor"


def test_frontend_does_not_embed_delete_step_contract():
    source = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    html = Path("ui/frontend/index.html").read_text(encoding="utf-8")

    assert "generate_text" not in source
    assert "const deleteSteps = [" not in source
    assert "const runSteps = [" not in source
    assert "const artifactKeys = [" not in source
    assert '<option value="video">' not in html
    assert '<option value="etsy">' not in html
    assert 'id="runFromStepSelect"' in html
    assert 'id="runUntilStepSelect"' in html
    assert "fromStep: runFromStepSelect.value" in source
    assert "untilStep: runUntilStepSelect.value" in source
    assert 'action: "delete_explicit"' in source
    assert 'target: "topic"' in source
    assert "yes: true" in source
    assert 'action: "artifact_report"' in source
    assert 'action: "quality_report"' in source
    assert 'action: "config_report"' in source
    assert 'data-state-action="config_get"' in html
    assert 'data-state-action="config_set"' in html
    assert 'configAction: stateAction === "config_get" ? "get" : "validate"' in source
    assert "renderConfigGetReport" in source
    assert 'id="configKeyInput"' in html
    assert 'id="configValueInput"' in html
    assert 'action: "regenerate"' in source
    assert 'data-state-action="artifact_history"' in html
    assert 'data-state-action="artifact_import_draft"' in html
    assert 'data-state-action="artifact_approve"' in html
    assert 'data-state-action="artifact_diff_approved"' in html
    assert 'data-state-action="artifact_publish_approved"' in html
    assert 'data-state-action="artifact_restore_draft"' in html
    assert 'data-state-action="artifact_restore_approved"' in html
    assert 'id="revisionSelect"' in html
    assert 'id="editableSourceInput"' in html
    assert 'id="editableArtifactEditor"' in html
    assert 'id="promptPurposeSelect"' in html
    assert 'id="promptRevisionSelect"' in html
    assert 'id="promptFileInput"' in html
    assert 'id="promptTemplateEditor"' in html
    assert 'id="packagePathInput"' in html
    assert 'id="packageTargetTopicInput"' in html
    assert 'id="exportPackageDirInput"' in html
    assert 'id="exportPackageProfileSelect"' in html
    assert 'id="exportPackageAllowMissingCheckbox"' in html
    assert 'id="exportPackageOverwriteCheckbox"' in html
    assert 'id="thumbnailSourceInput"' in html
    assert 'id="topicSummary"' in html
    assert 'data-state-action="thumbnail_attach"' in html
    assert 'data-export-package-action="readiness"' in html
    assert 'data-export-package-action="package"' in html
    assert 'id="jobsTabPanel"' in html
    assert 'id="jobIdInput"' in html
    assert 'id="jobLimitInput"' in html
    assert 'id="jobStreamSelect"' in html
    assert 'id="jobTailInput"' in html
    assert 'id="jobFollowLogsCheckbox"' in html
    assert 'id="jobSummary"' in html
    assert 'data-job-action="list"' in html
    assert 'data-job-action="logs"' in html
    assert 'data-job-action="retry"' in html
    assert 'data-job-action="cancel"' in html
    assert 'id="maintenanceTabPanel"' in html
    assert 'id="maintenanceStepSelect"' in html
    assert 'id="maintenanceArtifactSelect"' in html
    assert 'id="maintenanceSummary"' in html
    assert 'data-diagnostic-action="doctor"' in html
    assert 'data-diagnostic-action="inspect"' in html
    assert 'data-queue-action="add"' in html
    assert 'data-queue-action="list"' in html
    assert 'data-queue-action="run"' in html
    assert 'data-queue-action="clear"' in html
    assert 'data-maintenance-action="update_step"' in html
    assert 'data-maintenance-action="lock_artifact"' in html
    assert 'data-maintenance-action="clean_all"' in html
    assert 'data-package-action="export"' in html
    assert 'data-package-action="restore"' in html
    assert 'data-state-action="artifact_save_draft_text"' in html
    assert 'data-state-action="prompt_save_text"' in html
    assert 'data-state-action="prompt_validate"' in html
    assert 'data-state-action="prompt_diff"' in html
    assert 'data-state-action="prompt_history"' in html
    assert 'data-state-action="prompt_import_file"' in html
    assert 'data-state-action="prompt_export"' in html
    assert 'data-state-action="prompt_restore"' in html
    assert 'artifactAction: "history"' in source
    assert 'artifactAction: "restore"' in source
    assert 'artifactAction: "import"' in source
    assert 'artifactAction: "approve"' in source
    assert 'artifactAction: "diff"' in source
    assert 'artifactAction: "publish"' in source
    assert "downstream_regeneration" in source
    assert "Plan CLI" in source
    assert "Run CLI" in source
    assert 'action: "artifact_inline_import"' in source
    assert 'action: "prompt_inline_import"' in source
    assert 'action: "prompt_report"' in source
    assert 'promptAction: stateAction === "prompt_validate" ? "validate" : "diff"' in source
    assert 'promptAction: "import"' in source
    assert 'promptAction: "export"' in source
    assert "Prompt file" in source
    assert "renderPromptValidation" in source
    assert "renderPromptDiff" in source
    assert 'action: "topic_package"' in source
    assert 'action: "export_package"' in source
    assert "setTopicSummary" in source
    assert "Required deliverables" in source
    assert "Optional deliverables" in source
    assert "Publish handoff" in source
    assert "Thumbnail policy" in source
    assert "renderThumbnailAction" in source
    assert 'artifactAction: "thumbnail"' in source
    assert "checklist_path" in source
    assert 'action: "job_report"' in source
    assert "renderJobReport" in source
    assert "renderJobRetry" in source
    assert "fetchJobSnapshot" in source
    assert "/api/job-snapshot" in source
    assert "startJobFollow" in source
    assert "payload.yes = true" in source
    assert 'action: "maintenance"' in source
    assert 'action: "queue"' in source
    assert 'action: "diagnostic"' in source
    assert "renderMaintenanceResult" in source
    assert "renderQueueResult" in source
    assert "renderDiagnosticResult" in source
    assert "renderExportPackageReport" in source
    assert "Job id:" in source
    assert 'id="stateTabPanel"' in html
    assert 'id="regenerateArtifactSelect"' in html
    assert "Validate Config is not available" not in source
