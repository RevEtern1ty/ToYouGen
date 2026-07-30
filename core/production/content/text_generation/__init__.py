from __future__ import annotations

from importlib import import_module


_EXPORTS = {
    "ensure_parent": "core.production.content.text_generation.io",
    "read_json": "core.production.content.text_generation.io",
    "write_json": "core.production.content.text_generation.io",
    "write_text": "core.production.content.text_generation.io",
    "extract_json_array": "core.production.content.text_generation.json_parser",
    "extract_json_object": "core.production.content.text_generation.json_parser",
    "parse_json_response": "core.production.content.text_generation.json_parser",
    "StructuredTextGenerationService": "core.production.content.text_generation.generation_service",
    "MockStructuredTextGenerationEngine": "core.production.content.text_generation.mock_engine",
    "LocalHttpTextProvider": "core.production.content.text_generation.providers",
    "MockTextProvider": "core.production.content.text_generation.providers",
    "TextGenerationProvider": "core.production.content.text_generation.providers",
    "create_text_generation_provider": "core.production.content.text_generation.providers",
    "get_outline_candidates_dir": "core.production.content.text_generation.artifact_store",
    "get_prompts_dir": "core.production.content.text_generation.artifact_store",
    "get_raw_responses_dir": "core.production.content.text_generation.artifact_store",
    "get_scene_plan_candidates_dir": "core.production.content.text_generation.artifact_store",
    "get_scene_script_candidates_dir": "core.production.content.text_generation.artifact_store",
    "get_text_generation_dir": "core.production.content.text_generation.artifact_store",
    "load_selected_outline": "core.production.content.text_generation.artifact_store",
    "load_selected_scene_plan": "core.production.content.text_generation.artifact_store",
    "load_selected_scene_scripts": "core.production.content.text_generation.artifact_store",
    "next_candidate_path": "core.production.content.text_generation.artifact_store",
    "save_outline_candidate": "core.production.content.text_generation.artifact_store",
    "save_prompt": "core.production.content.text_generation.artifact_store",
    "save_raw_response": "core.production.content.text_generation.artifact_store",
    "save_scene_plan_candidate": "core.production.content.text_generation.artifact_store",
    "save_scene_script_candidate": "core.production.content.text_generation.artifact_store",
    "save_selected_outline": "core.production.content.text_generation.artifact_store",
    "save_selected_scene_plan": "core.production.content.text_generation.artifact_store",
    "save_selected_scene_scripts": "core.production.content.text_generation.artifact_store",
    "OutlineDocument": "core.production.content.text_generation.models",
    "OutlineSection": "core.production.content.text_generation.models",
    "ScenePlan": "core.production.content.text_generation.models",
    "SceneScript": "core.production.content.text_generation.models",
    "SceneScriptsDocument": "core.production.content.text_generation.models",
    "ScenesDocument": "core.production.content.text_generation.models",
    "build_outline_prompt": "core.production.content.text_generation.prompt_builder",
    "build_scene_plan_prompt": "core.production.content.text_generation.prompt_builder",
    "build_scene_script_prompt": "core.production.content.text_generation.prompt_builder",
    "get_config_value": "core.production.content.text_generation.prompt_builder",
    "validate_assembled_script": "core.production.content.text_generation.validators",
    "validate_outline": "core.production.content.text_generation.validators",
    "validate_scene_script_against_plan": "core.production.content.text_generation.validators",
    "validate_scene_scripts": "core.production.content.text_generation.validators",
    "validate_scene_scripts_against_plan": "core.production.content.text_generation.validators",
    "validate_scenes": "core.production.content.text_generation.validators",
    "validate_scenes_against_outline": "core.production.content.text_generation.validators",
}

__all__ = sorted(_EXPORTS)


def __getattr__(name: str):
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(module_name)
    value = getattr(module, name)
    globals()[name] = value
    return value
