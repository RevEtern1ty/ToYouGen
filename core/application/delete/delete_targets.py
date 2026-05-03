STEP_DELETE_TARGETS = {
    "fact_check": ["facts.yaml"],
    "generate_text": ["script.txt"],
    "validate_script": ["script_validation.json"],
    "fact_check_script": ["claims.json", "script_fact_report.json"],
    "tts_generate": ["audio.mp3", "audio.json"],
    "generate_images": ["images"],
    "generate_video": ["video.mp4"],
    "generate_shorts": ["shorts"],
    "generate_metadata": ["metadata.json"],
    "generate_markdown": ["content.md"],
    "generate_pdf": ["output.pdf"],
}

LOCKS_FILE_NAME = ".locks.json"
PIPELINE_RESULT_FILE_NAME = "pipeline_result.json"

__all__ = [
    "LOCKS_FILE_NAME",
    "PIPELINE_RESULT_FILE_NAME",
    "STEP_DELETE_TARGETS",
]
