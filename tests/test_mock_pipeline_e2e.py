"""Run a full offline batch workflow and check its saved outputs."""

import json
from pathlib import Path

import yaml

import core.pipeline.pipeline as pipeline
import core.application.pipeline_operation.health_pipeline as health_pipeline
import core.production.assets.generate_images as generate_images
import core.production.assets.tts_generate as tts_generate
import core.production.content.assemble_script as assemble_script
import core.production.content.fact_check as fact_check
import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scene_scripts as generate_scene_scripts
import core.production.content.generate_scenes as generate_scenes
import core.production.content.script_fact_check.fact_check_script as fact_check_script
import core.production.content.script_fact_check.local_source_loader as local_source_loader
import core.production.content.text_generation.artifact_store as artifact_store
import core.production.content.validate_script as validate_script
import core.production.content.validate_topic as validate_topic
import core.production.products.video.generate_metadata as generate_metadata
import core.production.products.video.generate_shorts as generate_shorts
import core.production.products.video.generate_video as generate_video
import core.production.products.etsy.generate_markdown as generate_markdown
import core.production.products.etsy.generate_pdf as generate_pdf
from core.application.artifacts.draft_service import ArtifactDraftService
from core.domain.artifacts.draft import DraftValidationState
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.pipeline.artifacts import (
    EXPECTED_ARTIFACTS,
    MARKDOWN_PATH,
    PDF_PATH,
    SHORTS_DIR,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.production.content.script_integrity import calculate_script_sha256


def test_default_text_pipeline_succeeds_at_mvp_boundary(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    _write_topic_input(data_root, "demo")
    _patch_runtime_roots(data_root, output_root, monkeypatch)

    status_updates = []
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)

    result = pipeline.run("demo", mock=True, fail_fast=True)

    assert result.is_success()
    assert result.product == "text"
    assert [step.name for step in result.steps] == [
        "validate_topic",
        "fact_check",
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
    ]
    assert status_updates == [("demo", "processing"), ("demo", "done")]

    health = health_pipeline.build_health_report("demo")
    assert health["product"] == "text"
    assert all(step["status"] == "done" for step in health["steps"])
    assert [step["name"] for step in health["steps"]] == [
        step.name for step in result.steps
    ]

    saved_result = json.loads(
        (output_root / "demo" / "pipeline_result.json").read_text(encoding="utf-8")
    )
    assert saved_result["product"] == "text"
    assert saved_result["text_provider"] == "mock"

    scenes = json.loads(
        (output_root / "demo" / "scenes.json").read_text(encoding="utf-8")
    )["scenes"]
    refs = [
        ArtifactRef(ArtifactKind.OUTLINE),
        ArtifactRef(ArtifactKind.SCENE_PLAN),
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        *[
            ArtifactRef(ArtifactKind.SCENE, scene["id"])
            for scene in scenes
        ],
        *[
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene["id"])
            for scene in scenes
        ],
    ]
    revision_store = RevisionStore(output_root)
    revisions = [
        revision
        for ref in refs
        for revision in revision_store.list_revisions("demo", ref)
    ]
    generation_run_id = saved_result["context"]["generation_run_id"]
    assert generation_run_id.startswith("run_")
    assert len(revisions) == len(refs)
    assert {revision.generation_run_id for revision in revisions} == {
        generation_run_id
    }
    assert {revision.provider for revision in revisions} == {"mock"}
    assert all(revision.model for revision in revisions)

    prompt_generated_revisions = [
        revision
        for revision in revisions
        if revision.artifact_ref.kind != ArtifactKind.FINAL_SCRIPT
    ]
    assert all(
        revision.prompt_revision_id
        for revision in prompt_generated_revisions
    )
    assert {
        revision.prompt_revision_id
        for revision in prompt_generated_revisions
    } == {
        "default_outline_v2",
        "default_scene_plan_v2",
        "default_scene_script_v1",
    }
    rendered_records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (
            output_root
            / "demo"
            / "text_factory"
            / "prompts"
            / "rendered"
            / generation_run_id
        ).glob("*/*/rendered_prompt.json")
    ]
    assert len(rendered_records) == len(scenes) + 2
    assert {
        rendered["prompt_revision_id"]
        for rendered in rendered_records
    } == {
        "default_outline_v2",
        "default_scene_plan_v2",
        "default_scene_script_v1",
    }
    assert {
        rendered["generation_run_id"]
        for rendered in rendered_records
    } == {generation_run_id}
    assert {rendered["provider"] for rendered in rendered_records} == {
        "mock"
    }
    assert all(rendered["model"] for rendered in rendered_records)
    for rendered in rendered_records:
        render_dir = (
            output_root
            / "demo"
            / "text_factory"
            / "prompts"
            / "rendered"
            / generation_run_id
            / rendered["stage"]
            / rendered["rendered_prompt_id"]
        )
        assert (render_dir / "combined.txt").read_text(
            encoding="utf-8"
        ) == (
            rendered["system_text"].rstrip()
            + "\n\n"
            + rendered["user_text"].rstrip()
        )

    outline_revision = revision_store.list_revisions(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
    )[0]
    draft_service = ArtifactDraftService(
        DraftStore(output_root),
        revision_store,
    )
    draft_service.create_draft_from_revision(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
        outline_revision.revision_id,
        content={"title": "Manual draft survives rebuild"},
    )
    (data_root / "demo" / "context.txt").write_text(
        "Changed context forces a complete text rebuild.",
        encoding="utf-8",
    )

    rerun = pipeline.run("demo", mock=True, fail_fast=True)

    current_draft = draft_service.get_current_draft(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
    )
    assert rerun.is_success()
    assert current_draft.content == {"title": "Manual draft survives rebuild"}
    assert current_draft.validation_state == DraftValidationState.STALE
    assert len(
        revision_store.list_revisions(
            "demo",
            ArtifactRef(ArtifactKind.OUTLINE),
        )
    ) == 2


def test_full_video_pipeline_succeeds_in_isolated_mock_mode(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    _write_topic_input(data_root, "demo")
    _patch_runtime_roots(data_root, output_root, monkeypatch)

    status_updates = []
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)

    result = pipeline.run(
        "demo",
        mock=True,
        product="video",
        fail_fast=True,
    )

    assert result.is_success()
    assert [step.name for step in result.steps] == [
        "validate_topic",
        "fact_check",
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
        "tts_generate",
        "generate_images",
        "generate_video",
        "generate_shorts",
        "generate_metadata",
    ]
    assert all(step.message == "done" for step in result.steps)
    assert status_updates == [("demo", "processing"), ("demo", "done")]

    topic_output = output_root / "demo"
    discovered = discover_artifacts(topic_output)
    assert set(EXPECTED_ARTIFACTS).issubset(discovered)
    assert SHORTS_DIR in discovered

    facts = yaml.safe_load((topic_output / "facts.yaml").read_text(encoding="utf-8"))
    assert facts[0]["verification_scope"] == "local_context_only"
    assert facts[0]["internet_verified"] is False

    fact_report = json.loads(
        (topic_output / "script_fact_report.json").read_text(encoding="utf-8")
    )
    assert fact_report["verification_scope"] == "offline_local_sources"
    assert fact_report["internet_verification_performed"] is False
    assert fact_report["evidence_count"] > 0
    assert fact_report["limitations"]
    assert fact_report["script_sha256"] == calculate_script_sha256(
        topic_output / "script.txt"
    )

    health = health_pipeline.build_health_report("demo")
    assert health["product"] == "video"
    assert all(step["status"] == "done" for step in health["steps"])
    assert [step["name"] for step in health["steps"]] == [
        step.name for step in result.steps
    ]

    saved_result = json.loads(
        (topic_output / "pipeline_result.json").read_text(encoding="utf-8")
    )
    assert saved_result["success"] is True
    assert saved_result["mode"] == "MOCK"
    assert saved_result["product"] == "video"
    assert saved_result["text_provider"] == "mock"


def test_full_etsy_pipeline_succeeds_in_isolated_mock_mode(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    _write_topic_input(data_root, "demo")
    _patch_runtime_roots(data_root, output_root, monkeypatch)

    status_updates = []
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)

    result = pipeline.run(
        "demo",
        mock=True,
        product="etsy",
        fail_fast=True,
    )

    assert result.is_success()
    assert [step.name for step in result.steps] == [
        "validate_topic",
        "fact_check",
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
        "generate_markdown",
        "generate_pdf",
    ]
    assert all(step.message == "done" for step in result.steps)
    assert status_updates == [("demo", "processing"), ("demo", "done")]

    topic_output = output_root / "demo"
    discovered = discover_artifacts(topic_output)
    assert MARKDOWN_PATH in discovered
    assert PDF_PATH in discovered
    assert Path(discovered[MARKDOWN_PATH]).read_text(encoding="utf-8").startswith(
        "# Demo\n\n"
    )
    assert Path(discovered[PDF_PATH]).read_bytes().startswith(b"%PDF-1.4")

    health = health_pipeline.build_health_report("demo")
    assert health["product"] == "etsy"
    assert all(step["status"] == "done" for step in health["steps"])
    assert [step["name"] for step in health["steps"]][-2:] == [
        "generate_markdown",
        "generate_pdf",
    ]

    saved_result = json.loads(
        (topic_output / "pipeline_result.json").read_text(encoding="utf-8")
    )
    assert saved_result["success"] is True
    assert saved_result["mode"] == "MOCK"
    assert saved_result["product"] == "etsy"
    assert saved_result["text_provider"] == "mock"


def _write_topic_input(data_root: Path, topic: str) -> None:
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text(
        "title: Demo Topic\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text(
        "The Demo Republic was founded in 1901. "
        "Its first archive opened in 1902.",
        encoding="utf-8",
    )
    (topic_dir / "config.yaml").write_text(
        "\n".join(
            [
                "script:",
                "  generation:",
                "    provider: mock",
                "images:",
                "  images_per_scene: 1",
                "  max_images: 100",
                "pipeline:",
                "  retry_count: 1",
                "  step_timeout_sec: 30",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _patch_runtime_roots(data_root: Path, output_root: Path, monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(health_pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(health_pipeline, "OUTPUT_DIR", output_root)

    monkeypatch.setattr(validate_topic, "DATA_DIR", data_root)
    monkeypatch.setattr(fact_check, "DATA_DIR", data_root)
    monkeypatch.setattr(fact_check, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_root)
    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scenes, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scene_scripts, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(validate_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(fact_check_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(local_source_loader, "DATA_DIR", data_root)
    monkeypatch.setattr(local_source_loader, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)

    monkeypatch.setattr(tts_generate, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_images, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_video, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_shorts, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_metadata, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_markdown, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_pdf, "OUTPUT_DIR", output_root)
