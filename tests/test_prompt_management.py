"""Check template validation, scoped overrides and version history."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from core.application.prompts import (
    PromptHistoryService,
    PromptRenderService,
    PromptTemplateService,
)
from core.domain.prompts import (
    PromptIntegrityError,
    PromptRenderError,
    PromptScope,
    PromptStage,
)
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    build_outline_prompt,
    build_scene_plan_prompt,
    build_scene_script_prompt,
)
from exceptions.validation import ValidationError


FIXED_TIME = datetime(2026, 7, 30, 12, 0, tzinfo=timezone.utc)
DEFAULT_PROMPT_IDS = {
    "outline": "default_outline_v2",
    "scene_plan": "default_scene_plan_v2",
    "scene_script": "default_scene_script_v1",
}
PROMPT_HASHES = {
    "outline": "7f073f58559fc295df4a1e8085e60de2fd6a2189159afa83e49bf9b59587831a",
    "scene_plan": "7bb249de59142768de3bc8a5f7783650eb103595a3e37b5fd863bcfe0c40c803",
    "scene_script": "3aa9cf5ae6125c2c36b116151ffdbb60b811304a23820c1b8ab97cd71b1613e7",
}
DEFAULT_PROMPT_HASHES = {
    "outline": "5e9f9336b0b7fa725b1e52a98e70dff1d608c0a9bb4c120cb94373f142e869eb",
    "scene_plan": "db1448628c2c1a22f9117d4a382957c210cf534a904e6a9cf4023acf66c2f197",
    "scene_script": "d33727fb232c4f61a3d78a139543f98e9a476fee673ba9274c3910754d07372a",
}


def test_builtin_defaults_load_validate_and_separate_sections(tmp_path):
    template_service, _ = _services(tmp_path)

    for stage in (
        PromptStage.OUTLINE,
        PromptStage.SCENE_PLAN,
        PromptStage.SCENE_SCRIPT,
    ):
        revision = template_service.get_default_template(stage)

        assert revision.scope == PromptScope.DEFAULT
        assert revision.topic_id is None
        assert revision.prompt_revision_id == DEFAULT_PROMPT_IDS[stage.value]
        assert len(revision.content_sha256) == 64
        assert revision.system_template
        assert revision.user_template
        assert template_service.validate_template(revision).valid is True


def test_global_and_topic_selection_fallback_and_reset(tmp_path):
    template_service, _ = _services(tmp_path)
    default = template_service.get_active_template(
        "demo",
        PromptStage.OUTLINE,
    )
    global_revision = _create_clone(
        template_service,
        default,
        scope=PromptScope.GLOBAL,
        system_template="Global system",
    )
    template_service.select_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.GLOBAL,
        prompt_revision_id=global_revision.prompt_revision_id,
    )

    assert (
        template_service.get_active_template(
            "demo",
            PromptStage.OUTLINE,
        ).prompt_revision_id
        == global_revision.prompt_revision_id
    )

    topic_revision = _create_clone(
        template_service,
        global_revision,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        system_template="Topic system",
    )
    template_service.select_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        prompt_revision_id=topic_revision.prompt_revision_id,
    )

    assert (
        template_service.get_active_template(
            "demo",
            PromptStage.OUTLINE,
        ).prompt_revision_id
        == topic_revision.prompt_revision_id
    )
    assert (
        template_service.reset_topic_override(
            "demo",
            PromptStage.OUTLINE,
        ).prompt_revision_id
        == global_revision.prompt_revision_id
    )
    assert (
        template_service.reset_global_selection(
            PromptStage.OUTLINE,
        ).prompt_revision_id
        == default.prompt_revision_id
    )


def test_revisions_are_immutable_and_content_hash_is_verified(tmp_path):
    template_service, _ = _services(tmp_path)
    default = template_service.get_default_template(PromptStage.OUTLINE)
    revision = _create_clone(
        template_service,
        default,
        scope=PromptScope.TOPIC,
        topic_id="demo",
    )

    with pytest.raises(FileExistsError, match="already exists"):
        template_service.store.save_revision(revision)

    revision_path = template_service.store.revision_path(
        PromptScope.TOPIC,
        PromptStage.OUTLINE,
        revision.prompt_revision_id,
        topic_id="demo",
    )
    payload = revision_path.read_text(encoding="utf-8")
    revision_path.write_text(
        payload.replace("Built-in story and outline prompt", "Tampered prompt"),
        encoding="utf-8",
    )
    with pytest.raises(PromptIntegrityError, match="content hash"):
        template_service.store.load_revision(
            PromptScope.TOPIC,
            PromptStage.OUTLINE,
            revision.prompt_revision_id,
            topic_id="demo",
        )


def test_variable_validation_rejects_all_invalid_render_cases(tmp_path):
    template_service, render_service = _services(tmp_path)
    revision = template_service.create_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        name="Typed prompt",
        description="Typed prompt validation fixture.",
        system_template="System {{ enabled }}",
        user_template="Count={{ count }} Payload={{ payload }}",
        variable_schema={
            "enabled": {"type": "boolean", "required": True},
            "count": {"type": "integer", "required": True},
            "payload": {"type": "string", "required": True},
        },
    )
    template_service.select_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        prompt_revision_id=revision.prompt_revision_id,
    )

    with pytest.raises(PromptRenderError, match="missing: count"):
        render_service.render_preview(
            "demo",
            PromptStage.OUTLINE,
            {"enabled": True, "payload": "value"},
        )
    with pytest.raises(PromptRenderError, match="unknown prompt variables"):
        render_service.render_preview(
            "demo",
            PromptStage.OUTLINE,
            {
                "enabled": True,
                "count": 1,
                "payload": "value",
                "extra": "forbidden",
            },
        )
    with pytest.raises(PromptRenderError, match="must have type integer"):
        render_service.render_preview(
            "demo",
            PromptStage.OUTLINE,
            {"enabled": True, "count": "1", "payload": "value"},
        )
    with pytest.raises(PromptRenderError, match="unresolved placeholder"):
        render_service.render_preview(
            "demo",
            PromptStage.OUTLINE,
            {
                "enabled": True,
                "count": 1,
                "payload": "{{ unresolved }}",
            },
        )

    with pytest.raises(PromptRenderError, match="unclosed placeholder"):
        template_service.create_template_revision(
            stage=PromptStage.OUTLINE,
            scope=PromptScope.TOPIC,
            topic_id="demo",
            name="Malformed",
            description="",
            system_template="System",
            user_template="{{ payload",
            variable_schema={
                "payload": {"type": "string", "required": True},
            },
        )
    with pytest.raises(PromptRenderError, match="non-empty"):
        template_service.create_template_revision(
            stage=PromptStage.OUTLINE,
            scope=PromptScope.TOPIC,
            topic_id="demo",
            name="Empty",
            description="",
            system_template="",
            user_template="",
            variable_schema={},
        )


def test_preview_and_persisted_render_keep_exact_sections_and_metadata(
    tmp_path,
):
    template_service, render_service = _services(tmp_path)
    variables = _outline_variables()
    preview = render_service.render_preview(
        "demo",
        PromptStage.OUTLINE,
        variables,
        provider="mock",
        model="mock-v1",
    )

    assert preview.system_text.startswith("You are planning")
    assert preview.user_text.startswith("Topic: demo")
    assert preview.combined_text == (
        f"{preview.system_text}\n\n{preview.user_text}"
    )
    assert not (tmp_path / "output").exists()

    rendered = render_service.render_for_generation(
        "demo",
        PromptStage.OUTLINE,
        variables,
        generation_run_id="run_test",
        provider="mock",
        model="mock-v1",
    )
    loaded = template_service.store.load_rendered_prompt(
        "demo",
        "run_test",
        PromptStage.OUTLINE,
        rendered.rendered_prompt_id,
    )
    render_dir = template_service.store.rendered_prompt_root(rendered)

    assert loaded == rendered
    assert loaded.provider == "mock"
    assert loaded.model == "mock-v1"
    assert (render_dir / "system.txt").read_text(encoding="utf-8") == (
        rendered.system_text
    )
    assert (render_dir / "user.txt").read_text(encoding="utf-8") == (
        rendered.user_text
    )
    assert (render_dir / "combined.txt").read_text(encoding="utf-8") == (
        rendered.combined_text
    )
    with pytest.raises(FileExistsError):
        template_service.store.persist_rendered_prompt(rendered)


def test_history_compare_and_restore_create_a_new_selected_revision(tmp_path):
    template_service, _ = _services(tmp_path)
    history = PromptHistoryService(template_service)
    default = template_service.get_default_template(PromptStage.OUTLINE)
    first = _create_clone(
        template_service,
        default,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        system_template="First system",
    )
    second = _create_clone(
        template_service,
        first,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        system_template="Second system",
    )
    template_service.select_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        prompt_revision_id=second.prompt_revision_id,
    )

    compared = history.compare_template_revisions(
        stage=PromptStage.OUTLINE,
        topic_id="demo",
        left_revision_id=first.prompt_revision_id,
        right_revision_id=second.prompt_revision_id,
    )
    restored = history.restore_template_revision(
        stage=PromptStage.OUTLINE,
        topic_id="demo",
        scope=PromptScope.TOPIC,
        prompt_revision_id=first.prompt_revision_id,
    )

    assert compared.changed is True
    assert "system_template" in compared.field_changes
    assert "-  \"system_template\": \"First system\"" in compared.diff
    assert restored.prompt_revision_id not in {
        first.prompt_revision_id,
        second.prompt_revision_id,
    }
    assert restored.parent_revision_id == first.prompt_revision_id
    assert restored.system_template == first.system_template
    assert restored.metadata["restored_from_revision_id"] == (
        first.prompt_revision_id
    )
    assert (
        template_service.get_active_template(
            "demo",
            PromptStage.OUTLINE,
        ).prompt_revision_id
        == restored.prompt_revision_id
    )
    assert len(
        history.list_template_revisions(
            stage=PromptStage.OUTLINE,
            scope=PromptScope.TOPIC,
            topic_id="demo",
        )
    ) == 3


def test_prompt_paths_reject_unsafe_topic_revision_and_run_ids(tmp_path):
    template_service, _ = _services(tmp_path)

    with pytest.raises(ValidationError):
        template_service.get_active_template(
            "../escape",
            PromptStage.OUTLINE,
        )
    with pytest.raises(PromptIntegrityError):
        template_service.store.revision_path(
            PromptScope.GLOBAL,
            PromptStage.OUTLINE,
            "../escape",
        )
    with pytest.raises(PromptIntegrityError):
        template_service.store.rendered_stage_root(
            "demo",
            "../escape",
            PromptStage.OUTLINE,
        )


def test_migrated_default_prompt_outputs_are_byte_equivalent():
    config = {
        "script": {
            "language": "uk",
            "style": "investigative",
            "tone": "measured",
            "target_duration_sec": 900,
            "words_per_minute": 152,
            "outline": {
                "target_sections": 4,
                "min_sections": 3,
                "max_sections": 5,
            },
            "scenes": {
                "scene_duration_sec": 55,
                "min_scene_duration_sec": 40,
                "max_scene_duration_sec": 70,
                "images_per_scene": 3,
            },
            "scene_mode": "fixed",
            "fixed_scene_count": 4,
            "max_scenes": 12,
        }
    }
    outline = {
        "topic": "demo_topic",
        "title": "Demo",
        "sections": [{"id": "section_001", "title": "Opening"}],
    }
    scene = {
        "id": "scene_007",
        "title": "Evidence",
        "duration_sec_estimate": 55,
        "narration_goal": "Explain evidence.",
    }
    prompts = {
        "outline": build_outline_prompt(
            topic=" demo_topic ",
            context_text=" Context line. ",
            facts_text="- fact_001: Fact line.",
            config=config,
        ),
        "scene_plan": build_scene_plan_prompt(
            topic=" demo_topic ",
            outline_json=outline,
            context_text=" Context line. ",
            facts_text="- fact_001: Fact line.",
            config=config,
        ),
        "scene_script": build_scene_script_prompt(
            topic=" demo_topic ",
            scene=scene,
            outline_json=outline,
            facts_text="- fact_001: Fact line.",
            config=config,
        ),
    }

    assert {
        name: hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        for name, prompt in prompts.items()
    } == PROMPT_HASHES

    default_outline = {
        "topic": "demo",
        "title": "Demo",
        "sections": [],
    }
    default_scene = {"id": "scene_001", "title": "Opening"}
    default_prompts = {
        "outline": build_outline_prompt(
            topic="demo",
            context_text="",
            facts_text="",
        ),
        "scene_plan": build_scene_plan_prompt(
            topic="demo",
            outline_json=default_outline,
            context_text="",
            facts_text="",
        ),
        "scene_script": build_scene_script_prompt(
            topic="demo",
            scene=default_scene,
            outline_json=default_outline,
            facts_text="",
        ),
    }
    assert {
        name: hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        for name, prompt in default_prompts.items()
    } == DEFAULT_PROMPT_HASHES


def test_invalid_active_prompt_fails_before_provider_invocation(tmp_path):
    template_service, render_service = _services(tmp_path)
    default = template_service.get_default_template(PromptStage.OUTLINE)
    variable_schema = dict(default.variable_schema)
    variable_schema["extra"] = {
        "type": "string",
        "required": True,
    }
    revision = template_service.create_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        name="Requires extra variable",
        description="",
        system_template=default.system_template,
        user_template=default.user_template + "\n{{ extra }}",
        variable_schema=variable_schema,
    )
    template_service.select_template_revision(
        stage=PromptStage.OUTLINE,
        scope=PromptScope.TOPIC,
        topic_id="demo",
        prompt_revision_id=revision.prompt_revision_id,
    )
    provider = CountingProvider()
    service = StructuredTextGenerationService(
        provider=provider,
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
        generation_run_id="run_invalid",
        prompt_render_service=render_service,
    )

    with pytest.raises(PromptRenderError, match="missing: extra"):
        service.generate_outline(
            topic="demo",
            context_text="Context.",
            facts_text="Facts.",
        )

    assert provider.calls == 0
    assert not (tmp_path / "output").exists()


class CountingProvider:
    def __init__(self) -> None:
        self.calls = 0

    def generate_text(self, prompt: str, *, purpose: str, config=None) -> str:
        self.calls += 1
        return "{}"


def _services(
    tmp_path,
) -> tuple[PromptTemplateService, PromptRenderService]:
    ids = iter(f"prompt_test_{index:03d}" for index in range(1, 50))
    store = PromptTemplateStore(
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
    )
    template_service = PromptTemplateService(
        store,
        clock=lambda: FIXED_TIME,
        id_factory=lambda: next(ids),
    )
    render_ids = iter(f"render_test_{index:03d}" for index in range(1, 50))
    render_service = PromptRenderService(
        template_service,
        clock=lambda: FIXED_TIME,
        id_factory=lambda: next(render_ids),
    )
    return template_service, render_service


def _create_clone(
    service: PromptTemplateService,
    source,
    *,
    scope: PromptScope,
    topic_id: str | None = None,
    system_template: str | None = None,
):
    return service.create_template_revision(
        stage=source.stage,
        scope=scope,
        topic_id=topic_id,
        parent_revision_id=source.prompt_revision_id,
        name=source.name,
        description=source.description,
        system_template=system_template or source.system_template,
        user_template=source.user_template,
        variable_schema=source.variable_schema,
    )


def _outline_variables() -> dict[str, str]:
    return {
        "topic": "demo",
        "profile_block": (
            "Language: en\n"
            "Style: documentary\n"
            "Tone: serious\n"
            "Target duration seconds: 60"
        ),
        "context_text": "Context.",
        "facts_text": "Facts.",
        "section_limits_suffix": "",
        "output_schema": '{"topic":"string"}',
    }
