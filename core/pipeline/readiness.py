from dataclasses import dataclass

from core.production.content.text_generation.providers import (
    resolve_text_generation_provider_name,
)
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class PipelineExecutionProfile:
    mode: str
    product: str
    text_provider: str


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

    return PipelineExecutionProfile(
        mode="MOCK" if mock else "REAL",
        product=product,
        text_provider=text_provider,
    )
