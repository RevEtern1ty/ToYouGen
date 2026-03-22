import math
from pathlib import Path
from core.application.common.script_parser import extract_scenes


def build_pipeline_plan(script_path, config):

    """
    Build execution plan based on script and generation config.
    """

    script_path = Path(script_path)

    scenes = extract_scenes(script_path)

    scene_count = len(scenes)

    images_per_scene = config.images_per_scene
    total_images = scene_count * config.images_per_scene

    tts_time = scene_count * 4
    image_time = math.ceil(total_images / config.image_workers) * 5
    video_time = 15

    estimated_time_sec = tts_time + image_time + video_time

    return {
        "scene_count": scene_count,
        "images_per_scene": config.images_per_scene,
        "total_images": total_images,
        "estimated_time_sec": estimated_time_sec,
    }