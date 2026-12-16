"""Generate structured outlines, scene plans and scene scripts."""

from core.production.content.text_generation.io import (
    ensure_parent,
    read_json,
    write_json,
    write_text,
)
from core.production.content.text_generation.json_parser import (
    extract_json_array,
    extract_json_object,
    parse_json_response,
)
from core.production.content.text_generation.generation_service import (
    StructuredTextGenerationService,
)
from core.production.content.text_generation.mock_engine import (
    MockStructuredTextGenerationEngine,
)
from core.production.content.text_generation.providers import (
    LocalHttpTextProvider,
    MockTextProvider,
    TextGenerationProvider,
    create_text_generation_provider,
)
from core.production.content.text_generation.artifact_store import (
    get_outline_candidates_dir,
    get_prompts_dir,
    get_raw_responses_dir,
    get_scene_plan_candidates_dir,
    get_scene_script_candidates_dir,
    get_text_generation_dir,
    load_selected_outline,
    load_selected_scene_plan,
    load_selected_scene_scripts,
    next_candidate_path,
    save_outline_candidate,
    save_prompt,
    save_raw_response,
    save_scene_plan_candidate,
    save_scene_script_candidate,
    save_selected_outline,
    save_selected_scene_plan,
    save_selected_scene_scripts,
)
from core.production.content.text_generation.models import (
    OutlineDocument,
    OutlineSection,
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt,
    build_scene_plan_prompt,
    build_scene_script_prompt,
    get_config_value,
)
from core.production.content.text_generation.validators import (
    validate_assembled_script,
    validate_outline,
    validate_scene_script_against_plan,
    validate_scene_scripts,
    validate_scene_scripts_against_plan,
    validate_scenes,
    validate_scenes_against_outline,
)

__all__ = [
    "OutlineDocument",
    "OutlineSection",
    "ScenePlan",
    "SceneScript",
    "SceneScriptsDocument",
    "ScenesDocument",
    "StructuredTextGenerationService",
    "MockStructuredTextGenerationEngine",
    "LocalHttpTextProvider",
    "MockTextProvider",
    "TextGenerationProvider",
    "build_outline_prompt",
    "build_scene_plan_prompt",
    "build_scene_script_prompt",
    "ensure_parent",
    "extract_json_array",
    "extract_json_object",
    "get_outline_candidates_dir",
    "get_config_value",
    "get_prompts_dir",
    "get_raw_responses_dir",
    "get_scene_plan_candidates_dir",
    "get_scene_script_candidates_dir",
    "get_text_generation_dir",
    "load_selected_outline",
    "load_selected_scene_plan",
    "load_selected_scene_scripts",
    "next_candidate_path",
    "parse_json_response",
    "read_json",
    "save_outline_candidate",
    "save_prompt",
    "save_raw_response",
    "save_scene_plan_candidate",
    "save_scene_script_candidate",
    "save_selected_outline",
    "save_selected_scene_plan",
    "save_selected_scene_scripts",
    "validate_assembled_script",
    "validate_outline",
    "validate_scene_script_against_plan",
    "validate_scene_scripts",
    "validate_scene_scripts_against_plan",
    "validate_scenes",
    "validate_scenes_against_outline",
    "write_json",
    "write_text",
    "create_text_generation_provider",
]
