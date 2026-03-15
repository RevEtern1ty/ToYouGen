from core.utils.script_parser import extract_scenes


def build_pipeline_plan(script_path, config):

    scenes = extract_scenes(script_path)

    scene_count = len(scenes)

    total_images = scene_count * config.images_per_scene

    return {
        "scene_count": scene_count,
        "images_per_scene": config.images_per_scene,
        "total_images": total_images,}