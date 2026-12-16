"""Check health reports against the registered topics and their files."""

from core.application.pipeline_operation.health_pipeline import build_steps
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.planning.plan import build_pipeline_plan
from core.pipeline.registry.step_registry import build_pipeline_steps


def test_health_step_sequence_comes_from_product_registry():
    artifacts = _empty_health_artifacts()

    for product in ("text", "video", "etsy", "all"):
        health_names = [item["name"] for item in build_steps(artifacts, None, product)]
        registry_names = [item.name for item in build_pipeline_steps(product)]
        assert health_names == registry_names


def test_health_uses_requires_for_blocked_status():
    artifacts = _empty_health_artifacts()
    steps = {item["name"]: item for item in build_steps(artifacts, None, "text")}

    assert steps["fact_check"]["status"] == "missing"
    assert steps["generate_outline"]["status"] == "blocked"
    assert steps["generate_outline"]["reason"] == "requires facts_path"

    artifacts["facts"] = True
    steps = {item["name"]: item for item in build_steps(artifacts, None, "text")}
    assert steps["generate_outline"]["status"] == "missing"


def test_health_requires_audio_metadata_to_complete_tts():
    artifacts = _empty_health_artifacts()
    artifacts["script"] = True
    artifacts["script_validation"] = True
    artifacts["audio"] = True

    steps = {item["name"]: item for item in build_steps(artifacts, None, "video")}

    assert steps["tts_generate"]["status"] == "missing"

    artifacts["audio_meta"] = True
    steps = {item["name"]: item for item in build_steps(artifacts, None, "video")}
    assert steps["tts_generate"]["status"] == "done"


def test_health_blocks_etsy_documents_without_script_validation():
    artifacts = _empty_health_artifacts()
    artifacts["script"] = True

    steps = {item["name"]: item for item in build_steps(artifacts, None, "etsy")}

    assert steps["generate_markdown"]["status"] == "blocked"
    assert steps["generate_markdown"]["reason"] == "requires script_validation_path"

    artifacts["script_validation"] = True
    steps = {item["name"]: item for item in build_steps(artifacts, None, "etsy")}
    assert steps["generate_markdown"]["status"] == "missing"


def test_pipeline_plan_prefers_structured_scene_count(tmp_path):
    script_path = tmp_path / "script.txt"
    script_path.write_text(
        "Title: Demo\n\n"
        "Scene 1: One\nNarration one.\n\n"
        "Scene 2: Two\nNarration two.\n",
        encoding="utf-8",
    )
    config = GenerationConfig.from_dict(
        {"images": {"images_per_scene": 2, "max_images": 20}}
    )

    structured = build_pipeline_plan(
        script_path,
        config,
        product="video",
        scene_count=2,
    )
    legacy = build_pipeline_plan(script_path, config, product="video")

    assert structured["scene_count"] == 2
    assert structured["total_images"] == 4
    assert legacy["scene_count"] == 5


def _empty_health_artifacts():
    return {
        "outline": False,
        "scenes": False,
        "scene_scripts": False,
        "script": False,
        "script_validation": False,
        "audio": False,
        "audio_meta": False,
        "images_count": 0,
        "video": False,
        "shorts": False,
        "metadata": False,
        "markdown": False,
        "pdf": False,
        "facts": False,
        "scene_count": 0,
        "claims": False,
        "script_fact_report": False,
        "fact_check_summary": None,
    }
