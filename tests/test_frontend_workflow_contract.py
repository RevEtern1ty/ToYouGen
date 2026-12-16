"""Verify browser actions follow the supported workspace workflow."""

from pathlib import Path


def test_frontend_navigation_consumes_backend_workflow_truth() -> None:
    state = Path("ui/frontend/state.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")

    assert "workflowStageForView" in state
    assert 'return stage?.state || "FAILED"' in state
    assert 'request(topicPath(topicId, "/production"))' in app
    assert "applyProductionSnapshot" in app
    assert "workflow?.stages || []" in views
    assert "stage.views.map" in views
    assert "if ([\"audio\", \"visuals\", \"render\"]" not in state
    nav_contract = state.split("export function navStatus", 1)[1].split(
        "export function countText",
        1,
    )[0]
    assert "GENERATED" not in nav_contract


def test_polling_is_visibility_aware_and_has_idle_backoff() -> None:
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")

    assert "ACTIVE: 1500" in app
    assert "IDLE: 15000" in app
    assert "HIDDEN: 60000" in app
    assert "MAX_BACKOFF: 60000" in app
    assert 'document.addEventListener("visibilitychange"' in app
    assert "document.hidden" in app
    assert "window.setTimeout" in app
    assert "pollFailureCount += 1" in app
    assert "setInterval" not in app


def test_polling_uses_a_content_free_cross_tab_lease() -> None:
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")

    assert "JOB_POLL_LEASE_MS = 20000" in app
    assert "claimJobPollLease()" in app
    assert "releaseJobPollLease()" in app
    assert 'window.addEventListener("pagehide", releaseJobPollLease)' in app
    lease = app.split("function claimJobPollLease", 1)[1].split(
        "function releaseJobPollLease",
        1,
    )[0]
    assert "state.jobs" not in lease
    assert "content" not in lease
    assert "secret" not in lease


def test_responsive_accessibility_contract_has_touch_and_status_support() -> None:
    index = Path("ui/frontend/index.html").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    styles = Path("ui/frontend/styles.css").read_text(encoding="utf-8")

    assert 'role="status" aria-live="polite"' in index
    assert 'aria-label="Stage ${index + 1}' in views
    assert 'aria-current="${active ? "step" : "false"}"' in views
    assert "button:focus-visible" in styles
    assert "min-height: 44px" in styles
    assert "@media (max-width: 720px)" in styles
    assert "overflow-x: hidden" in styles
    assert ".workflow-stages" in styles


def test_first_run_is_guided_without_terminal_commands() -> None:
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    routes = Path("ui/backend/workspace_api.py").read_text(encoding="utf-8")
    english = Path("ui/frontend/i18n/en.json").read_text(encoding="utf-8")

    assert "doctor.first_run.eyebrow" in views
    assert "Guided setup" in english
    assert "Back up and migrate" in english
    assert "Open Settings" in english
    assert "Open Projects" in english
    assert 'body: { confirmation: "MIGRATE" }' in app
    assert 'r"/api/operator/migrate"' in routes


def test_provider_settings_expose_privacy_qualification_and_pricing_truth() -> None:
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    routes = Path("ui/backend/workspace_api.py").read_text(encoding="utf-8")
    english = Path("ui/frontend/i18n/en.json").read_text(encoding="utf-8")

    assert '"remote_http"' in views
    assert "setting-text-remote-consent" in views
    assert "setting-remote-host-preview" in views
    assert "portable_secret_store_consent" in app
    assert 't("settings.secret.delete_text")' in views
    assert "Delete the stored text-provider key" in english
    assert "field_help.provider_qualification.label" in english
    assert "never run automatically" in english
    assert "/api/operator/provider-qualification" in app
    assert "field_help.pricing_information.label" in english
    assert "Unknown or expired prices" in english
    assert 'r"/api/operator/provider-qualification"' in routes
