"""Static contracts for the browser-facing Repurpose Studio workflow."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "ui" / "frontend"


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_product_editor_exposes_immutable_history_visuals_and_downloads() -> None:
    source = _read("ui/frontend/repurpose.js")

    for contract in (
        'data-action="repurpose-select-revision"',
        "visualSelect(slot.visual_revision_id, disabled)",
        "collectRightsConfirmations()",
        "/exports/${encodeURIComponent(item.export_id)}/download",
        "?package=customer",
        "?package=marketplace",
        'banner("warning", "repurpose.historical")',
    ):
        assert contract in source

    assert 'data-dirty="true"' in source
    assert 'data-action="repurpose-preview-page"' in source
    assert 'data-action="repurpose-restore-slot"' in source
    assert 'body.value = slot.dataset.originalBody || ""' in source
    assert 'class="technical-details"' in source
    assert 'loading="lazy" decoding="async"' in source


def test_dirty_state_is_cleared_only_after_a_discarding_action_succeeds() -> None:
    source = _read("ui/frontend/repurpose.js")
    handler = source[
        source.index("export async function handleRepurposeAction") :
        source.index("function overviewPanel")
    ]

    guard_block = handler[
        handler.index("if (discardsDirtyForm)") : handler.index('if (action === "repurpose-tab")')
    ]
    assert "if (!guard()) return true" in guard_block
    assert "markClean()" not in guard_block
    assert "await render();" in handler
    assert "if (discardsDirtyForm) markClean();" in handler


def test_global_action_runner_blocks_double_clicks_and_exposes_busy_state() -> None:
    source = _read("ui/frontend/app.js")
    runner = source[source.index("async function runAction") : source.index("function errorMessage")]

    assert "button.disabled = true" in runner
    assert 'button.setAttribute("aria-busy", "true")' in runner
    assert "button.disabled = wasDisabled" in runner
    assert 'button.removeAttribute("aria-busy")' in runner


def test_tutorial_progress_is_resumable_without_polluting_project_state() -> None:
    source = _read("ui/frontend/repurpose.js")
    app = _read("ui/frontend/app.js")

    assert 'const TUTORIAL_KEY = "toyougen.repurposeGuide.v1"' in source
    assert "resumableTutorialStep()" in source
    assert "localStorage.getItem(TUTORIAL_KEY)" in source
    assert "localStorage.setItem(TUTORIAL_KEY" in source
    assert "model.tutorialStep !== null" in source
    assert "repurposeTourClose.click()" in app
    assert 'event.key !== "Escape"' in app


def test_switching_projects_clears_repurpose_catalog_and_filters() -> None:
    source = _read("ui/frontend/repurpose.js")
    topic_switch = source[source.index("if (model.topicId !== topicId)") :]

    assert "model.knowledge = null" in topic_switch
    assert "model.selected = null" in topic_switch
    assert 'model.knowledgeFilters = { query: "", itemType: "", reviewState: "", offset: 0 }' in topic_switch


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
    assert "flex-wrap: wrap" in styles
    assert "@media (max-width: 1440px)" in styles
    assert ".repurpose-design-presets" in styles
    tablet_guards = re.findall(
        r"@media \(max-width: 1180px\) \{"
        r"(.*?)"
        r"\n\}",
        styles,
        flags=re.DOTALL,
    )
    tablet_guard = "\n".join(tablet_guards)
    assert ".topbar-actions" in tablet_guard
    assert "overflow-x: auto" in tablet_guard
    assert ".repurpose-metrics" in tablet_guard
    assert "repeat(2, minmax(0, 1fr))" in tablet_guard


def test_workspace_api_streams_only_the_selected_immutable_export() -> None:
    source = _read("ui/backend/workspace_api.py")

    assert 'r"(?P<product_id>[^/]+)/exports/(?P<export_id>[^/]+)/download"' in source
    assert "root / archive_name" in source
    assert "download_name=service.exporter.download_filename" in source
    assert 'package not in {"customer", "marketplace"}' in source


def test_product_workspace_v2_exposes_tiered_variants_health_and_publish_flow() -> None:
    source = _read("ui/frontend/repurpose.js")
    for contract in (
        'const tabs = ["content", "design", "preview", "listing", "publish", "export"]',
        'data-action="repurpose-auto-compose"',
        'data-action="repurpose-select-variant"',
        'data-action="repurpose-product-health"',
        'data-action="repurpose-create-product-line"',
        'repurpose.variant.quick',
        'repurpose.variant.customize',
        'repurpose.variant.advanced',
        'model.preview?.variant_id',
        'latest?.listing_mockups?.mockups',
    ):
        assert contract in source
    assert 'const KNOWLEDGE_TYPES = ["fact", "event", "person", "place", "concept", "question", "cause_effect", "comparison", "statistic", "definition", "relationship", "period", "claim", "visual_candidate", "learning_objective"]' in source
    assert 'item.status === "blocked" || item.fit === "unavailable"' in source
    assert 'fit?.status !== "blocked" && fit?.fit' in source

    styles = _read("ui/frontend/styles.css")
    for selector in (
        ".variant-studio",
        ".variant-picker",
        ".health-area-grid",
        ".mockup-grid",
    ):
        assert selector in styles


def test_step24_http_routes_remain_thin_and_variant_preview_is_isolated() -> None:
    routes = _read("ui/backend/workspace_api.py")
    handler = _read("ui/backend/repurpose_handler.py")
    for contract in (
        '"repurpose_engine"',
        '"repurpose_relation_upsert"',
        '"repurpose_variant_create"',
        '"repurpose_product_line_create"',
        '"repurpose_product_health"',
    ):
        assert contract in handler
    assert 'r"(?P<product_id>[^/]+)/variants/(?P<variant_id>[^/]+)/"' in routes
    assert 'variant_id=params.get("variant_id", "default")' in routes
