STEP_DEPENDENCIES = {
    "validate_topic": ["fact_check", "generate_text", "validate_script", "fact_check_script", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "fact_check": ["generate_text", "validate_script", "fact_check_script", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "generate_text": ["validate_script", "fact_check_script", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "validate_script": ["fact_check_script", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "fact_check_script": [],
    "tts_generate": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_images": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_video": ["generate_shorts", "generate_metadata"],
    "generate_shorts": [],
    "generate_metadata": [],
    "generate_markdown": ["generate_pdf"],
    "generate_pdf": [],
}
