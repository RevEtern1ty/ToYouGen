from dataclasses import dataclass


# These keys are used by pipeline steps, artifact discovery, status, health,
# skip/resume logic, and update flows.

FACTS_PATH = "facts_path"

OUTLINE_PATH = "outline_path"
SCENES_PATH = "scenes_path"
SCENE_SCRIPTS_PATH = "scene_scripts_path"
SCRIPT_PATH = "script_path"
SCRIPT_VALIDATION_PATH = "script_validation_path"
CLAIMS_PATH = "claims_path"
SCRIPT_FACT_REPORT_PATH = "script_fact_report_path"
MARKDOWN_PATH = "markdown_path"
PDF_PATH = "pdf_path"

AUDIO_PATH = "audio_path"
AUDIO_META_PATH = "audio_meta_path"

IMAGES_DIR = "images_dir"

VIDEO_PATH = "video_path"
SHORTS_DIR = "shorts_dir"
METADATA_PATH = "metadata_path"
SUBTITLES_PATH = "subtitles_path"
THUMBNAIL_PATH = "thumbnail_path"


EXPECTED_ARTIFACTS = [
    FACTS_PATH,
    OUTLINE_PATH,
    SCENES_PATH,
    SCENE_SCRIPTS_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    CLAIMS_PATH,
    SCRIPT_FACT_REPORT_PATH,
    AUDIO_PATH,
    AUDIO_META_PATH,
    IMAGES_DIR,
    VIDEO_PATH,
    SUBTITLES_PATH,
]


ALL_ARTIFACT_KEYS = [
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
    SUBTITLES_PATH,
    THUMBNAIL_PATH,
]


@dataclass(frozen=True)
class ArtifactSpec:
    key: str
    path: str
    producer: str | None
    kind: str = "file"
    patterns: tuple[str, ...] = ()


ARTIFACT_SPECS = [
    ArtifactSpec(FACTS_PATH, "facts.yaml", "fact_check"),
    ArtifactSpec(OUTLINE_PATH, "outline.json", "generate_outline"),
    ArtifactSpec(SCENES_PATH, "scenes.json", "generate_scenes"),
    ArtifactSpec(SCENE_SCRIPTS_PATH, "scene_scripts.json", "generate_scene_scripts"),
    ArtifactSpec(SCRIPT_PATH, "script.txt", "assemble_script"),
    ArtifactSpec(SCRIPT_VALIDATION_PATH, "script_validation.json", "validate_script"),
    ArtifactSpec(CLAIMS_PATH, "claims.json", "fact_check_script"),
    ArtifactSpec(SCRIPT_FACT_REPORT_PATH, "script_fact_report.json", "fact_check_script"),
    ArtifactSpec(MARKDOWN_PATH, "script.md", "generate_markdown"),
    ArtifactSpec(PDF_PATH, "script.pdf", "generate_pdf"),
    ArtifactSpec(AUDIO_PATH, "audio.mp3", "tts_generate"),
    ArtifactSpec(AUDIO_META_PATH, "audio.json", "tts_generate"),
    ArtifactSpec(
        IMAGES_DIR,
        "images",
        "generate_images",
        kind="directory",
        patterns=("*.png", "*.jpg", "*.jpeg", "*.webp"),
    ),
    ArtifactSpec(VIDEO_PATH, "video.mp4", "generate_video"),
    ArtifactSpec(SUBTITLES_PATH, "subtitles.srt", "generate_subtitles"),
    ArtifactSpec(THUMBNAIL_PATH, "thumbnail.jpg", None),
    ArtifactSpec(
        SHORTS_DIR,
        "shorts",
        "generate_shorts",
        kind="directory",
        patterns=("*.mp4", "*.mov", "*.mkv"),
    ),
    ArtifactSpec(METADATA_PATH, "metadata.json", "generate_metadata"),
]

ARTIFACTS_BY_KEY = {spec.key: spec for spec in ARTIFACT_SPECS}
ARTIFACTS_BY_PATH = {spec.path: spec for spec in ARTIFACT_SPECS}
ARTIFACT_TO_STEP = {
    spec.path: spec.producer
    for spec in ARTIFACT_SPECS
    if spec.producer is not None
}

STEP_ARTIFACT_TARGETS = {
    "fact_check": ["facts.yaml"],
    "generate_outline": [
        "outline.json",
        "text_generation/outline_candidates",
        "text_generation/outline_selected.json",
        "text_generation/raw_responses/outline",
    ],
    "generate_scenes": [
        "scenes.json",
        "text_generation/scene_plan_candidates",
        "text_generation/scenes_selected.json",
        "text_generation/raw_responses/scene_plan",
    ],
    "generate_scene_scripts": [
        "scene_scripts.json",
        "text_generation/scene_script_candidates",
        "text_generation/scene_scripts_selected.json",
        "text_generation/raw_responses/scene_scripts",
    ],
    "assemble_script": ["script.txt"],
    "validate_script": ["script_validation.json"],
    "fact_check_script": ["claims.json", "script_fact_report.json"],
    "tts_generate": ["audio.mp3", "audio.json"],
    "generate_images": ["images"],
    "generate_video": ["video.mp4", "video.json"],
    "generate_subtitles": ["subtitles.srt", "subtitles.json"],
    "generate_shorts": ["shorts"],
    "generate_metadata": ["metadata.json"],
    "generate_markdown": ["script.md"],
    "generate_pdf": ["script.pdf", "script.pdf.json"],
}


def get_artifact_spec(key: str) -> ArtifactSpec:
    return ARTIFACTS_BY_KEY[key]


def artifact_path(key: str) -> str:
    return get_artifact_spec(key).path
