"""Verify provider and input checks before pipeline execution."""

import pytest

import cli.main as cli_main
import core.pipeline.pipeline as pipeline
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.readiness import validate_pipeline_readiness
from exceptions.validation import ValidationError


def test_mock_mode_overrides_provider_and_allows_video_product():
    profile = validate_pipeline_readiness(
        _config("local_http"),
        mock=True,
        product="video",
    )

    assert profile.mode == "MOCK"
    assert profile.product == "video"
    assert profile.text_provider == "mock"


def test_real_mode_rejects_configured_mock_provider():
    with pytest.raises(
        ValidationError,
        match="REAL mode cannot use script.generation.provider=mock",
    ):
        validate_pipeline_readiness(
            _config("mock"),
            mock=False,
            product="text",
        )


def test_real_text_mode_accepts_local_http_without_network_call():
    profile = validate_pipeline_readiness(
        _config("local_http"),
        mock=False,
        product="text",
    )

    assert profile.mode == "REAL"
    assert profile.text_provider == "local_http"


@pytest.mark.parametrize("product", ["video", "all"])
def test_real_mode_rejects_mock_only_asset_products(product):
    with pytest.raises(
        ValidationError,
        match=f"product={product} is not available in REAL mode",
    ):
        validate_pipeline_readiness(
            _config("local_http"),
            mock=False,
            product=product,
        )


def test_pipeline_rejects_real_mock_config_before_runtime_writes(monkeypatch):
    status_updates = []
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_dir: _config("mock"),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )

    with pytest.raises(ValidationError, match="Pipeline preflight failed"):
        pipeline.run("demo", mock=False, product="text")

    assert status_updates == []


def test_cli_returns_controlled_error_for_real_run_with_mock_provider(monkeypatch):
    status_updates = []
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_dir: _config("mock"),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
    monkeypatch.setattr("sys.argv", ["toyougen", "run", "demo"])

    assert cli_main.main() == 2
    assert status_updates == []


def test_real_local_http_dry_run_exposes_execution_profile(monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_dir: _config("local_http"),
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "discover_artifacts", lambda topic_dir: {})
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: pytest.fail("dry run must not update topic status"),
    )

    result = pipeline.run(
        "demo",
        mock=False,
        product="text",
        dry_run=True,
    )

    assert result.mode == "REAL"
    assert result.text_provider == "local_http"
    assert result.steps == []


def _config(provider: str) -> GenerationConfig:
    return GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": provider,
                    "endpoint": "http://localhost:11434/api/generate",
                    "model": "llama3.1:8b",
                }
            }
        }
    )
