from core.pipeline.artifacts.artifacts import (
    FACTS_PATH,
    OUTLINE_PATH,
    SCENES_PATH,
    SCENE_SCRIPTS_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    CLAIMS_PATH,
    SCRIPT_FACT_REPORT_PATH,
    MARKDOWN_PATH,
    PDF_PATH,
    AUDIO_PATH,
    AUDIO_META_PATH,
    IMAGES_DIR,
    VIDEO_PATH,
    SHORTS_DIR,
    METADATA_PATH,
    EXPECTED_ARTIFACTS,
    ALL_ARTIFACT_KEYS,
    ArtifactSpec,
    ARTIFACT_SPECS,
    ARTIFACTS_BY_KEY,
    ARTIFACTS_BY_PATH,
    ARTIFACT_TO_STEP,
    STEP_ARTIFACT_TARGETS,
    artifact_path,
    get_artifact_spec,)


def __getattr__(name: str):
    if name in {"is_complete_artifact", "validate_artifact"}:
        from core.pipeline.artifacts.validation import (
            is_complete_artifact,
            validate_artifact,
        )

        return {
            "is_complete_artifact": is_complete_artifact,
            "validate_artifact": validate_artifact,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "FACTS_PATH",
    "OUTLINE_PATH",
    "SCENES_PATH",
    "SCENE_SCRIPTS_PATH",
    "SCRIPT_PATH",
    "SCRIPT_VALIDATION_PATH",
    "CLAIMS_PATH",
    "SCRIPT_FACT_REPORT_PATH",
    "MARKDOWN_PATH",
    "PDF_PATH",
    "AUDIO_PATH",
    "AUDIO_META_PATH",
    "IMAGES_DIR",
    "VIDEO_PATH",
    "SHORTS_DIR",
    "METADATA_PATH",
    "EXPECTED_ARTIFACTS",
    "ALL_ARTIFACT_KEYS",
    "ArtifactSpec",
    "ARTIFACT_SPECS",
    "ARTIFACTS_BY_KEY",
    "ARTIFACTS_BY_PATH",
    "ARTIFACT_TO_STEP",
    "STEP_ARTIFACT_TARGETS",
    "artifact_path",
    "get_artifact_spec",
    "is_complete_artifact",
    "validate_artifact",]
