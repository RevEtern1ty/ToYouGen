"""Build the production specification from effective project settings."""

from __future__ import annotations

from pathlib import Path

from core.application.config.generation_config_loader import load_generation_config
from core.domain.config.generation_config import GenerationConfig
from core.domain.production_spec import EffectiveProjectSpec, EffectiveRenderSpec
from core.domain.rendering import RenderRequest


def effective_project_spec(
    topic_id: str,
    *,
    data_dir: Path,
) -> EffectiveProjectSpec:
    topic_root = Path(data_dir) / topic_id
    config_path = topic_root / "config.yaml"
    config = (
        load_generation_config(topic_root)
        if config_path.is_file()
        else GenerationConfig.from_dict({})
    )
    return EffectiveProjectSpec.from_config(topic_id, config)


def effective_render_spec(
    topic_id: str,
    request: RenderRequest,
    *,
    data_dir: Path,
) -> EffectiveRenderSpec:
    project_spec = effective_project_spec(topic_id, data_dir=data_dir)
    maximum = project_spec.config["video"]["max_duration_sec"]
    return EffectiveRenderSpec.from_request(
        project_spec,
        request,
        max_duration_sec=maximum,
    )
