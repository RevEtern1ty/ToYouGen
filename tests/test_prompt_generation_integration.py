import json

import core.production.content.text_generation.artifact_store as artifact_store
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.production.content.text_generation.generation_service import (
    StructuredTextGenerationService,
)
from core.production.content.text_generation.prompt_builder import build_outline_prompt


class CapturingProvider:
    def __init__(self, response):
        self.response = response
        self.prompts = []
        self.model = "test-model"

    def generate_text(self, prompt, *, purpose, config=None):
        self.prompts.append((purpose, prompt))
        return json.dumps(self.response)


def test_active_prompt_revision_drives_provider_and_persists_render(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    monkeypatch.setenv("TOYOUGEN_JOB_ID", "job-test-prompt")
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    store = PromptTemplateStore(output_dir)
    revision = PromptTemplateService(
        store,
        id_factory=lambda: "pr_outline_custom",
    ).save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="CUSTOM SYSTEM {{ topic }}",
        user_template="CUSTOM USER {{ context_text }}",
        variables_schema={
            "topic": {"type": "string", "required": True},
            "context_text": {"type": "string", "required": True},
        },
    )
    provider = CapturingProvider(_outline())
    service = StructuredTextGenerationService(
        provider=provider,
        output_dir=output_dir,
    )

    service.generate_outline(
        topic="demo",
        context_text="Editorial context",
        facts_text="",
    )

    prompt = provider.prompts[0][1]
    trace = service.prompt_trace("outline")
    assert prompt == "CUSTOM SYSTEM demo\n\nCUSTOM USER Editorial context\n"
    assert trace["prompt_revision_id"] == revision.revision_id
    assert trace["prompt_source"] == "active_template"
    assert trace["generation_run_id"] == "job-test-prompt"
    assert trace["provider"] == "CapturingProvider"
    assert list((output_dir / "demo" / "text_factory" / "prompts" / "rendered").glob("*"))


def test_default_prompt_remains_backward_compatible(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    provider = CapturingProvider(_outline())
    service = StructuredTextGenerationService(
        provider=provider,
        output_dir=output_dir,
    )

    service.generate_outline(
        topic="demo",
        context_text="Context",
        facts_text="Facts",
    )

    assert provider.prompts[0][1] == build_outline_prompt(
        topic="demo",
        context_text="Context",
        facts_text="Facts",
        config=None,
    )
    assert service.prompt_trace("outline")["prompt_source"] == "built_in_default"


def test_prompt_save_can_be_inactive_until_explicit_activation(tmp_path):
    store = PromptTemplateStore(tmp_path / "output")
    service = PromptTemplateService(store, id_factory=lambda: "pr_saved")
    revision = service.save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="System",
        user_template="User",
        activate=False,
    )

    assert not store.current_pointer_path("demo", PromptStage.OUTLINE).exists()
    service.activate_template("demo", PromptStage.OUTLINE, revision.revision_id)
    assert service.get_current_template("demo", PromptStage.OUTLINE) == revision


def _outline():
    return {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Introduce the subject.",
                "key_points": ["One"],
                "estimated_duration_sec": 60,
            }
        ],
    }
