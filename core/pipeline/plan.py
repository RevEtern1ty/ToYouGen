import math
from pathlib import Path
from core.domain.script_parser import extract_scenes
from core.domain.config.generation_config import GenerationConfig


def build_pipeline_plan(script_path: str | Path, config: GenerationConfig,)-> dict:

    """
    Build execution plan based on script and generation config.
    """

    script_path = Path(script_path)

    scenes = extract_scenes(script_path)
    scene_count = len(scenes)

    images_per_scene = config.images.images_per_scene
    max_images = config.images.max_images
    max_scenes = config.script.max_scenes

    if scene_count > max_scenes:
        raise ValueError(
            f"Too many scenes: {scene_count}. "
            f"Max allowed: {max_scenes}" )

    total_images = scene_count * images_per_scene

    if total_images > max_images:
        raise ValueError(
            f"Too many images requested: {total_images}. "
            f"Max allowed: {max_images}" )

    estimated_time_sec = estimate_pipeline_time_sec(
        scene_count=scene_count,
        total_images=total_images,
        config=config, )

    return {
        "script_path": str(script_path),
        "scene_count": scene_count,
        "images_per_scene": images_per_scene,
        "total_images": total_images,
        "estimated_time_sec": estimated_time_sec,
        "max_scenes": max_scenes,
        "max_images": max_images,
    }
def estimate_pipeline_time_sec( *, scene_count: int, total_images: int,
    config: GenerationConfig,) -> int:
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

    # TTS
    if config.tts.enabled:
        estimated += scene_count * tts_sec_per_scene

    # Images
    if config.images.enabled:
        estimated += total_images * image_sec_per_image

    # Video
    if config.video.enabled:
        estimated += video_base_sec

    # Shorts
    if config.shorts.enabled:
        estimated += config.shorts.count * shorts_sec_each

    # Metadata
    if config.metadata.enabled:
        estimated += metadata_sec

    return int(estimated)