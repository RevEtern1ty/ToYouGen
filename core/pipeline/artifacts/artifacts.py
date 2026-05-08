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


EXPECTED_ARTIFACTS = [
    SCRIPT_PATH,
    AUDIO_PATH,
    IMAGES_DIR,
    VIDEO_PATH,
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
]
