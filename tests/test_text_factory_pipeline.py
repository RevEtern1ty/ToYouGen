from pathlib import Path

from core.pipeline.pipeline import should_skip_step
from core.pipeline.registry.step_registry import StepDefinition, build_pipeline_steps
from core.pipeline.result import PipelineResult, StepResult


def test_video_pipeline_uses_text_factory_steps():
    names = [step.name for step in build_pipeline_steps("video")]

    assert names == [
        "validate_topic",
        "fact_check",
        "generate_outline",
        "generate_scenes",
        "generate_scene_scripts",
        "assemble_script",
        "validate_script",
        "fact_check_script",
        "tts_generate",
        "generate_images",
        "generate_video",
        "generate_shorts",
        "generate_metadata",
    ]
    assert "generate_text" not in names


def test_step_with_rebuilt_dependency_is_not_skipped():
    script_path = _test_output_path("rebuilt_script.txt")
    script_path.write_text("Scene 1: Demo", encoding="utf-8")

    result = PipelineResult(topic="demo", mode="MOCK")
    result.artifacts["script_path"] = str(script_path)
    result.add(
        StepResult(
            name="generate_scene_scripts",
            success=True,
            message="done",
        )
    )
    step = StepDefinition(
        name="assemble_script",
        fn=lambda: {},
        produces=["script_path"],
        depends_on=["generate_scene_scripts"],
    )

    assert not should_skip_step(step, result)


def test_step_with_existing_artifact_and_skipped_dependency_is_skipped():
    script_path = _test_output_path("skipped_script.txt")
    script_path.write_text("Scene 1: Demo", encoding="utf-8")

    result = PipelineResult(topic="demo", mode="MOCK")
    result.artifacts["script_path"] = str(script_path)
    result.add(
        StepResult(
            name="generate_scene_scripts",
            success=True,
            message="skipped",
        )
    )
    step = StepDefinition(
        name="assemble_script",
        fn=lambda: {},
        produces=["script_path"],
        depends_on=["generate_scene_scripts"],
    )

    assert should_skip_step(step, result)


def _test_output_path(name: str):
    path = Path("output") / ".test_text_factory" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
