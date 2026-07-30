import pytest

from core.service import prompt_template_service as prompts
from exceptions.validation import ValidationError


def test_prompt_template_renders_active_topic_template(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    monkeypatch.setattr(prompts, "DATA_DIR", data_dir)
    template_path = data_dir / "demo" / "prompts" / "outline.txt"
    template_path.parent.mkdir(parents=True)
    template_path.write_text(
        "CUSTOM {topic}\n{context_text}\n{facts_text}",
        encoding="utf-8",
    )

    rendered = prompts.render_prompt_template(
        "demo",
        "outline",
        fallback_prompt="fallback",
        variables={
            "context_text": "Context body.",
            "facts_text": "- fact_001: Local fact.",
        },
    )

    assert rendered == "CUSTOM demo\nContext body.\n- fact_001: Local fact."


def test_prompt_template_falls_back_when_no_active_template(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "DATA_DIR", tmp_path / "data")

    rendered = prompts.render_prompt_template(
        "demo",
        "outline",
        fallback_prompt="fallback prompt",
        variables={
            "context_text": "Context body.",
            "facts_text": "- fact_001: Local fact.",
        },
    )

    assert rendered == "fallback prompt"


def test_prompt_template_rejects_unknown_variables():
    report = prompts.validate_template_text("Bad {unknown}", "outline")

    assert report["ok"] is False
    assert report["errors"] == ["Unknown variables: unknown"]


def test_prompt_template_revision_history_and_restore(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(prompts, "DATA_DIR", tmp_path / "data")
    first = tmp_path / "first_prompt.txt"
    second = tmp_path / "second_prompt.txt"
    first.write_text("FIRST {topic} {context_text} {facts_text}", encoding="utf-8")
    second.write_text("SECOND {topic} {context_text} {facts_text}", encoding="utf-8")

    first_import = prompts.import_prompt_template("demo", "outline", "first_prompt.txt")
    prompts.import_prompt_template("demo", "outline", "second_prompt.txt")

    history = prompts.list_prompt_template_revisions("demo", "outline")
    revision_ids = {revision["revision_id"] for revision in history["revisions"]}
    assert first_import["revision"]["revision_id"] in revision_ids

    restored = prompts.restore_prompt_template_revision(
        "demo",
        "outline",
        first_import["revision"]["revision_id"],
    )

    active = prompts.active_prompt_template_path("demo", "outline")
    assert active.read_text(encoding="utf-8") == "FIRST {topic} {context_text} {facts_text}"
    assert restored["restored_from"] == first_import["revision"]["revision_id"]
    restored_history = prompts.list_prompt_template_revisions("demo", "outline")
    assert restored_history["revisions"][0]["event"] == "restore"


def test_prompt_template_rejects_unsafe_topic_path(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "DATA_DIR", tmp_path / "data")

    with pytest.raises(ValidationError):
        prompts.active_prompt_template_path("../outside", "outline")
