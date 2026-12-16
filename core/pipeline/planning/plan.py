"""Build the pipeline plan using the available scene and script data."""

import json
from pathlib import Path
from core.domain.script_parser import extract_scenes
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.registry.products import DEFAULT_PRODUCT


def build_pipeline_plan(
    script_path: str | Path,
    config: GenerationConfig,
    *,
    product: str = DEFAULT_PRODUCT,
    scene_count: int | None = None,
) -> dict:

    """
    Build execution plan based on script and generation config.
    """

    script_path = Path(script_path)

    if scene_count is None:
        scene_count = len(extract_scenes(script_path))
    if scene_count <= 0:
        raise ValueError("scene_count must be > 0")

    images_per_scene = config.images.images_per_scene
    max_images = config.images.max_images
    max_scenes = config.script.max_scenes

    if scene_count > max_scenes:
        raise ValueError(
            f"Too many scenes: {scene_count}. "
            f"Max allowed: {max_scenes}" )

    uses_video_assets = product in {"video", "all"}
    total_images = scene_count * images_per_scene if uses_video_assets else 0

    if total_images > max_images:
        raise ValueError(
            f"Too many images requested: {total_images}. "
            f"Max allowed: {max_images}" )

    estimated_time_sec = estimate_pipeline_time_sec(
        scene_count=scene_count,
        total_images=total_images,
        config=config,
        product=product, )

    return {
        "script_path": str(script_path),
        "product": product,
        "scene_count": scene_count,
        "images_per_scene": images_per_scene,
        "total_images": total_images,
        "estimated_time_sec": estimated_time_sec,
        "max_scenes": max_scenes,
        "max_images": max_images,
    }


def read_structured_scene_count(path: str | Path) -> int | None:
    path = Path(path)
    if not path.exists() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), list):
        return None
    count = len(data["scenes"])
    return count if count > 0 else None
def estimate_pipeline_time_sec( *, scene_count: int, total_images: int,
    config: GenerationConfig, product: str = DEFAULT_PRODUCT,) -> int:
    """
    Estimate pipeline runtime in seconds.

    """

    # Rough defaults for mock/early production planning.
    text_sec_per_scene = 2
    tts_sec_per_scene = 3
    image_sec_per_image = 8
    video_base_sec = 20
    shorts_sec_each = 10
    metadata_sec = 5

    estimated = 0

    # Text generation
    estimated += scene_count * text_sec_per_scene

    uses_video_assets = product in {"video", "all"}

    # TTS
    if uses_video_assets and config.tts.enabled:
        estimated += scene_count * tts_sec_per_scene

    # Images
    if uses_video_assets and config.images.enabled:
        estimated += total_images * image_sec_per_image

    # Video
    if uses_video_assets and config.video.enabled:
        estimated += video_base_sec

    # Shorts
    if uses_video_assets and config.shorts.enabled:
        estimated += config.shorts.count * shorts_sec_each

    # Metadata
    if uses_video_assets and config.metadata.enabled:
        estimated += metadata_sec

    return int(estimated)
