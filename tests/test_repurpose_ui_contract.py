"""Static contracts for the browser-facing Repurpose Studio workflow."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "ui" / "frontend"


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_product_editor_exposes_immutable_history_visuals_and_downloads() -> None:
    source = _read("ui/frontend/repurpose.js")

    for contract in (
        'data-action="repurpose-select-revision"',
        "visualSelect(slot.visual_revision_id)",
        "collectRightsConfirmations()",
        "/exports/${encodeURIComponent(item.export_id)}/download",
        'banner("warning", "repurpose.historical")',
    ):
        assert contract in source


def test_tutorial_progress_is_resumable_without_polluting_project_state() -> None:
    source = _read("ui/frontend/repurpose.js")

    assert 'const TUTORIAL_KEY = "toyougen.repurposeGuide.v1"' in source
    assert "resumableTutorialStep()" in source
    assert "localStorage.getItem(TUTORIAL_KEY)" in source
    assert "localStorage.setItem(TUTORIAL_KEY" in source


def test_help_center_and_locales_cover_the_repurpose_lifecycle() -> None:
    help_source = _read("ui/frontend/help-content.js")
    required_articles = (
        "repurpose_knowledge",
        "repurpose_verified",
        "repurpose_recommendations",
        "repurpose_cards",
        "repurpose_bundles",
        "repurpose_print",
        "repurpose_rights",
        "repurpose_ai",
        "repurpose_etsy",
        "repurpose_export",
        "repurpose_outdated",
        "repurpose_troubleshooting",
    )
    for article in required_articles:
        assert f'"{article}"' in help_source

    en = json.loads((FRONTEND / "i18n" / "en.json").read_text(encoding="utf-8"))
    ru = json.loads((FRONTEND / "i18n" / "ru.json").read_text(encoding="utf-8"))
    assert set(en) == set(ru)
    assert en["repurpose.rebuild_current"] == "Rebuild from current knowledge"
    assert ru["repurpose.rebuild_current"] == (
        "\u041f\u0435\u0440\u0435\u0441\u043e\u0431\u0440\u0430\u0442\u044c \u0438\u0437 "
        "\u0442\u0435\u043a\u0443\u0449\u0438\u0445 \u0437\u043d\u0430\u043d\u0438\u0439"
    )
    for article in required_articles:
        assert f"help.section.{article}.title" in en
        assert f"help.section.{article}.body" in en


def test_repurpose_layout_has_narrow_viewport_guards() -> None:
    styles = _read("ui/frontend/styles.css")

    assert "@media (max-width: 720px)" in styles
    assert ".repurpose-library" in styles
    assert ".repurpose-slot > *" in styles
    assert ".repurpose-hero" in styles
    assert "min-width: 0" in styles


def test_workspace_api_streams_only_the_selected_immutable_export() -> None:
    source = _read("ui/backend/workspace_api.py")

    assert 'r"(?P<product_id>[^/]+)/exports/(?P<export_id>[^/]+)/download"' in source
    assert 'root / "customer_download.zip", "application/zip"' in source
