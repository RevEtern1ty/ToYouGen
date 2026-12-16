"""Exercise the local server, browser routes and startup diagnostics."""

import errno
import re
from pathlib import Path

import pytest

from ui.app import parse_args
from core.pipeline.registry.step_registry import (
    pipeline_producer_step_names,
    supported_pipeline_products,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT
from ui.backend.command_builder import (
    build_delete_command,
    build_run_command,
    build_topic_command,
)
from ui.backend.routes import build_command
from ui.backend.server import create_server
from ui.backend.contract import build_ui_contract
from ui.backend.validation import ValidationError
from ui.core import command_builder as desktop_commands


def test_ui_contract_uses_pipeline_registry():
    contract = build_ui_contract()

    assert tuple(contract["products"]) == supported_pipeline_products()
    assert contract["products"][0] == DEFAULT_PRODUCT
    assert tuple(contract["delete_steps"]) == pipeline_producer_step_names()
    assert "generate_outline" in contract["delete_steps"]
    assert "generate_scenes" in contract["delete_steps"]
    assert "generate_scene_scripts" in contract["delete_steps"]
    assert "assemble_script" in contract["delete_steps"]
    assert "generate_text" not in contract["delete_steps"]


def test_backend_builders_accept_text_factory_steps():
    command = build_delete_command(
        "step",
        "demo_topic",
        step="generate_outline",
        dry_run=True,
    )

    assert command[-3:] == ["--step", "generate_outline", "--dry-run"]


def test_backend_builders_reject_stale_generate_text_step():
    with pytest.raises(ValidationError):
        build_delete_command(
            "step",
            "demo_topic",
            step="generate_text",
            dry_run=True,
        )


def test_backend_run_products_follow_pipeline_registry():
    command = build_run_command("demo_topic", "dry-run", "etsy")

    assert command[-4:] == ["--dry-run", "--mock", "--product", "etsy"]

    text_command = build_run_command("demo_topic", "mock", DEFAULT_PRODUCT)
    assert text_command[-2:] == ["--product", "text"]


def test_desktop_command_builder_uses_same_contract():
    assert desktop_commands.PRODUCTS == supported_pipeline_products()
    assert desktop_commands.STEPS == pipeline_producer_step_names()
    assert "generate_text" not in desktop_commands.STEPS


def test_topic_delete_uses_explicit_confirmed_delete_contract():
    desktop = desktop_commands.topic_delete("demo_topic")
    backend = build_delete_command("topic", "demo_topic", yes=True)

    assert desktop.args[-4:] == ["delete", "topic", "demo_topic", "--yes"]
    assert backend[-4:] == ["delete", "topic", "demo_topic", "--yes"]


def test_generic_backend_delete_action_is_rejected():
    with pytest.raises(ValidationError):
        build_topic_command("delete", "demo_topic")

    explicit = build_command(
        "delete_explicit",
        {"target": "topic", "topic": "demo_topic", "yes": True},
    )
    assert explicit[-4:] == ["delete", "topic", "demo_topic", "--yes"]


def test_desktop_doctor_command_matches_cli_contract():
    assert desktop_commands.environment_doctor().args[-1] == "doctor"


def test_frontend_is_a_typed_workspace_not_a_cli_command_form():
    source = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    html = Path("ui/frontend/index.html").read_text(encoding="utf-8")

    assert "generate_text" not in source
    assert "const deleteSteps = [" not in source
    assert '<option value="video">' not in html
    assert '<option value="etsy">' not in html
    assert "/api/command" not in source
    assert "subprocess" not in source
    assert 'topicPath(state.topicId, "/outline/draft")' in source
    assert 'topicPath(state.topicId, "/final-script/draft")' in source
    assert "project-dialog" in html


def test_browser_server_cli_accepts_loopback_hosts_only():
    assert parse_args([]).host == "127.0.0.1"
    assert parse_args(["--host", "localhost"]).host == "localhost"
    assert parse_args(["--host", "::1"]).host == "::1"
    with pytest.raises(SystemExit):
        parse_args(["--host", "0.0.0.0"])
    with pytest.raises(SystemExit):
        parse_args(["--port", "65536"])


def test_browser_server_can_bind_ipv6_loopback():
    try:
        server = create_server("::1", 0)
    except OSError as error:
        if error.errno in {errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL} or getattr(
            error, "winerror", None
        ) in {10047, 10049}:
            pytest.skip("IPv6 loopback is unavailable on this host")
        raise
    with server:
        assert server.server_address[0] == "::1"
        assert server.server_port > 0


def test_frontend_icon_buttons_and_mobile_layout_are_accessible():
    index = Path("ui/frontend/index.html").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    styles = Path("ui/frontend/styles.css").read_text(encoding="utf-8")
    icon_buttons = [
        *re.findall(
            r'<button\b[^>]*class="[^"]*icon-button[^"]*"[^>]*>',
            index,
            flags=re.DOTALL,
        ),
        *re.findall(
            r'<button\b[^>]*class="[^"]*icon-button[^"]*"[^>]*>',
            views,
            flags=re.DOTALL,
        ),
    ]

    assert icon_buttons
    assert all("aria-label=" in button for button in icon_buttons)
    assert ".main-view:focus-visible" in styles
    mobile_styles = styles.split("@media (max-width: 720px)", maxsplit=1)[1]
    assert ".workspace-shell.project-mode" in mobile_styles
    assert "grid-template-columns: minmax(0, 1fr)" in mobile_styles
    assert ".project-grid" in mobile_styles
