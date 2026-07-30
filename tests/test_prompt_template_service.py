from datetime import datetime, timezone

from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.prompts.template import PromptStage, calculate_template_sha256
from core.infrastructure.storage.prompt_store import PromptTemplateStore


def test_prompt_template_service_saves_revision_and_current_pointer(tmp_path):
    store = PromptTemplateStore(tmp_path / "output")
    service = PromptTemplateService(
        store,
        clock=lambda: datetime(2026, 7, 1, 16, 0, tzinfo=timezone.utc),
        id_factory=lambda: "pr_001",
    )

    revision = service.save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="System {{ topic }}",
        user_template="User {{ topic }}",
        variables_schema={"topic": {"type": "string"}},
    )

    assert revision.content_sha256 == calculate_template_sha256(
        system_template="System {{ topic }}",
        user_template="User {{ topic }}",
        variables_schema={"topic": {"type": "string"}},
    )
    assert service.get_current_template("demo", PromptStage.OUTLINE).revision_id == "pr_001"
    assert (
        tmp_path
        / "output"
        / "demo"
        / "text_factory"
        / "prompts"
        / "templates"
        / "outline"
        / "pr_001.json"
    ).is_file()


def test_prompt_template_restore_moves_current_pointer_without_new_revision(tmp_path):
    store = PromptTemplateStore(tmp_path / "output")
    ids = iter(["pr_001", "pr_002"])
    service = PromptTemplateService(store, id_factory=lambda: next(ids))
    service.save_template(
        "demo",
        PromptStage.SCENES,
        system_template="A",
        user_template="B",
    )
    service.save_template(
        "demo",
        PromptStage.SCENES,
        system_template="C",
        user_template="D",
    )

    restored = service.restore_template("demo", PromptStage.SCENES, "pr_001")

    assert restored.revision_id == "pr_001"
    assert store.load_current_revision_id("demo", PromptStage.SCENES) == "pr_001"
    assert [revision.revision_id for revision in service.list_revisions("demo", PromptStage.SCENES)] == [
        "pr_001",
        "pr_002",
    ]
