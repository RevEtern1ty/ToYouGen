STEP_DEPENDENCIES = {
    "validate_topic": ["fact_check", "generate_text", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "fact_check": ["generate_text", "tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "generate_text": ["tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "tts_generate": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_images": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_video": ["generate_shorts", "generate_metadata"],
    "generate_shorts": [],
    "generate_metadata": [],
    "generate_markdown": ["generate_pdf"],
    "generate_pdf": [],
}