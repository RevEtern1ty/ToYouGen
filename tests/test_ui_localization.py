"""Verify translated interface strings and language switching."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "ui" / "frontend"


def _catalog(locale: str) -> dict[str, str]:
    return json.loads(
        (FRONTEND / "i18n" / f"{locale}.json").read_text(encoding="utf-8")
    )


def test_english_and_russian_catalogs_have_identical_nonempty_keys() -> None:
    english = _catalog("en")
    russian = _catalog("ru")

    assert english.keys() == russian.keys()
    assert len(english) >= 250
    assert all(isinstance(value, str) and value.strip() for value in english.values())
    assert all(isinstance(value, str) and value.strip() for value in russian.values())


def test_help_center_has_all_required_bilingual_sections() -> None:
    english = _catalog("en")
    russian = _catalog("ru")
    required = (
        "about",
        "storage",
        "workflow",
        "first_video",
        "project",
        "research",
        "write",
        "review",
        "produce",
        "render",
        "deliver",
        "providers",
        "audio",
        "visuals",
        "ffmpeg",
        "revisions",
        "approval",
        "stale",
        "jobs",
        "backups",
        "exports",
        "settings",
        "privacy",
        "costs",
        "troubleshooting",
        "glossary",
    )

    for section in required:
        for suffix in ("title", "summary", "body"):
            key = f"help.section.{section}.{suffix}"
            assert english[key]
            assert russian[key]


def test_locale_fallback_and_persistence_are_explicit() -> None:
    source = (FRONTEND / "i18n.js").read_text(encoding="utf-8")

    assert 'const DEFAULT_LOCALE = "en"' in source
    assert 'const STORAGE_KEY = "toyougen.locale"' in source
    assert "localStorage.setItem(STORAGE_KEY" in source
    assert "selected[key] ?? fallback[key]" in source
    assert "\u27e6${key}\u27e7" in source


def test_normal_project_creation_never_requests_an_internal_id() -> None:
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    app = (FRONTEND / "app.js").read_text(encoding="utf-8")

    project_form = index.split('<form id="project-form"', 1)[1].split(
        "</form>", 1
    )[0]
    create_action = app.split("async function createProject", 1)[1].split(
        "async function renameProject", 1
    )[0]
    duplicate_action = app.split("async function duplicateProject", 1)[1].split(
        "async function archiveProject", 1
    )[0]

    assert "topic_id" not in project_form
    assert "Topic ID" not in project_form
    assert "topic_id:" not in create_action
    assert "new_topic_id" not in duplicate_action
    assert 'body: { title: title.trim() }' in duplicate_action


def test_i18n_assets_are_served_and_russian_allowlist_is_narrow() -> None:
    routes = (ROOT / "ui" / "backend" / "routes.py").read_text(encoding="utf-8")
    allowlist = json.loads(
        (ROOT / "scripts" / "repository_language_allowlist.json").read_text(
            encoding="utf-8"
        )
    )

    assert '"/frontend/i18n/en.json"' in routes
    assert '"/frontend/i18n/ru.json"' in routes
    prefixes = {entry["path_prefix"] for entry in allowlist["entries"]}
    assert "ui/frontend/i18n/ru.json" in prefixes
    assert "ui/frontend/" not in prefixes


def test_first_video_tutorial_is_resumable_and_has_eight_direct_steps() -> None:
    tutorial = (FRONTEND / "tutorial.js").read_text(encoding="utf-8")
    app = (FRONTEND / "app.js").read_text(encoding="utf-8")
    routes = (ROOT / "ui" / "backend" / "routes.py").read_text(encoding="utf-8")

    assert 'const STORAGE_KEY = "toyougen.firstVideoGuide.v1"' in tutorial
    assert tutorial.count("needsProject:") == 8
    for view in ("overview", "sources", "prompts", "final", "audio", "visuals", "render", "export"):
        assert f'view: "{view}"' in tutorial
    assert "localStorage.setItem(STORAGE_KEY" in tutorial
    assert '"tutorial-go"' in app
    assert '"tutorial-restart"' in app
    assert '"/frontend/tutorial.js"' in routes


def test_central_field_help_registry_covers_required_settings() -> None:
    source = (FRONTEND / "field-help.js").read_text(encoding="utf-8")
    routes = (ROOT / "ui" / "backend" / "routes.py").read_text(encoding="utf-8")
    required = {
        "text_provider",
        "model",
        "endpoint",
        "timeout",
        "retry_count",
        "default_language",
        "channel_style",
        "default_duration",
        "text_api_key",
        "application_port",
        "ffmpeg_path",
        "ffprobe_path",
        "asset_size_limit",
        "tts_provider",
        "tts_model",
        "tts_voice",
        "tts_endpoint",
        "tts_timeout",
        "tts_api_key",
        "provider_qualification",
        "pricing_information",
        "data_dir",
        "output_dir",
        "export_dir",
        "backup_dir",
    }

    for field in required:
        assert f'{field}: defineField("{field}"' in source
    assert 'translationKey: `field_help.${id}`' in source
    assert 'restartRequired' in source
    assert 'privacyImpact' in source
    assert '"/frontend/field-help.js"' in routes


def test_simple_prompt_mode_hides_raw_provider_templates() -> None:
    source = (FRONTEND / "views.js").read_text(encoding="utf-8")
    simple = source.split("function renderSimplePromptEditor", 1)[1].split(
        "function renderAdvancedPromptEditor", 1
    )[0]

    assert "active.user_template" not in simple
    assert "active.system_template" not in simple
    assert "prompt.simple.template_hidden" in simple
    assert "prompt.simple.${prompt.stage}.summary" in simple


def test_project_settings_refresh_effective_spec_after_save() -> None:
    source = (FRONTEND / "app.js").read_text(encoding="utf-8")
    save_settings = source.split("async function saveProjectSettings", 1)[1].split(
        "async function refreshAudio", 1
    )[0]

    assert "await refreshWorkspace(false);" in save_settings
    assert save_settings.index("await refreshWorkspace(false);") < save_settings.index(
        "renderSettings(cache.settings)"
    )


def test_primary_navigation_resets_main_scroll_position() -> None:
    source = (FRONTEND / "app.js").read_text(encoding="utf-8")
    render_current = source.split("async function renderCurrentView", 1)[1].split(
        "async function handleAction", 1
    )[0]
    settings_tabs = source.split("function changeSettingsTab", 1)[1].split(
        "async function openKnownFolder", 1
    )[0]

    assert "elements.main.scrollTop = 0;" in render_current
    assert "elements.main.scrollTop = 0;" in settings_tabs
