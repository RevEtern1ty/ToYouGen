"""Validate inputs and resolve the execution profile before a pipeline run."""

from dataclasses import dataclass

from core.application.legacy_surface_policy import legacy_media_notice
from core.production.content.text_generation.providers import (
    resolve_text_generation_provider_name,
)
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class PipelineExecutionProfile:
    mode: str
    product: str
    text_provider: str
    deprecation_notices: tuple[dict[str, str], ...] = ()


def validate_pipeline_readiness(
    config: object,
    *,
    mock: bool,
    product: str,
) -> PipelineExecutionProfile:
    """Validate execution adapters before the pipeline writes runtime state."""
    issues: list[str] = []

    try:
        text_provider = resolve_text_generation_provider_name(config, mock=mock)
    except ValueError as exc:
        text_provider = "mock"
        issues.append(str(exc))

    if not mock and product in {"video", "all"}:
        issues.append(
            f"product={product} is not available in REAL mode because TTS, image, "
            "video, and shorts adapters are mock-only"
        )

    if issues:
        raise ValidationError("Pipeline preflight failed: " + "; ".join(issues))

    deprecation = legacy_media_notice(product)
    return PipelineExecutionProfile(
        mode="MOCK" if mock else "REAL",
        product=product,
        text_provider=text_provider,
        deprecation_notices=(
            (deprecation.to_dict(),) if deprecation is not None else ()
        ),
    )
