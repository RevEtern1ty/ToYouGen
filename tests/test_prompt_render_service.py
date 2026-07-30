from datetime import datetime, timezone

import pytest

from core.application.prompts.prompt_render_service import PromptRenderService
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from exceptions.validation import ValidationError


def test_prompt_render_service_substitutes_variables_and_persists_preview(tmp_path):
    store = PromptTemplateStore(tmp_path / "output")
    PromptTemplateService(store, id_factory=lambda: "pr_001").save_template(
        "demo",
        PromptStage.SCENE_SCRIPT,
        system_template="Write in {{ language }}.",
        user_template="Scene {{ scene.id }}: {{ scene.title }}",
    )
    render_service = PromptRenderService(
        store,
        clock=lambda: datetime(2026, 7, 1, 17, 0, tzinfo=timezone.utc),
        id_factory=lambda: "render_001",
    )

    rendered = render_service.render(
        "demo",
        PromptStage.SCENE_SCRIPT,
        {"language": "en", "scene": {"id": "scene_004", "title": "Opening"}},
    )

    assert rendered.rendered_system == "Write in en."
    assert rendered.rendered_user == "Scene scene_004: Opening"
    assert rendered.combined_text == "Write in en.\n\nScene scene_004: Opening\n"
    assert (
        tmp_path
        / "output"
        / "demo"
        / "text_factory"
        / "prompts"
        / "rendered"
        / "render_001"
        / "scene_script.txt"
    ).read_text(encoding="utf-8") == rendered.combined_text


def test_prompt_render_service_fails_closed_for_missing_variable(tmp_path):
    store = PromptTemplateStore(tmp_path / "output")
    PromptTemplateService(store, id_factory=lambda: "pr_001").save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="System",
        user_template="Topic {{ topic }}",
    )

    with pytest.raises(ValidationError, match="Missing prompt variable: topic"):
        PromptRenderService(store).render("demo", PromptStage.OUTLINE, {})
