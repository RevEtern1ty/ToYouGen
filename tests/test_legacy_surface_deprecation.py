"""Keep the declared compatibility surfaces available during deprecation."""

from core.application.legacy_surface_policy import (
    LEGACY_REMOVAL_NOT_BEFORE,
    LEGACY_REMOVAL_VERSION,
    legacy_tk_notice,
)
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.readiness import validate_pipeline_readiness


def test_legacy_media_and_tk_surfaces_have_bounded_deprecation() -> None:
    profile = validate_pipeline_readiness(
        GenerationConfig.from_dict({}),
        mock=True,
        product="video",
    )
    media = profile.deprecation_notices[0]
    desktop = legacy_tk_notice().to_dict()

    assert media["removal_not_before"] == LEGACY_REMOVAL_NOT_BEFORE
    assert media["removal_version"] == LEGACY_REMOVAL_VERSION
    assert "Audio, Visuals, Render" in media["replacement"]
    assert desktop["replacement"] == "python -m ui.app"


def test_non_media_legacy_products_do_not_emit_the_notice() -> None:
    profile = validate_pipeline_readiness(
        GenerationConfig.from_dict({}),
        mock=True,
        product="text",
    )

    assert profile.deprecation_notices == ()
