# Step dependency graph (forward)
STEP_DEPENDENCIES = {
    "generate_text": ["tts_generate", "generate_images", "generate_video", "generate_shorts", "generate_metadata"],
    "tts_generate": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_images": ["generate_video", "generate_shorts", "generate_metadata"],
    "generate_video": ["generate_shorts", "generate_metadata"],
    "generate_shorts": [],
    "generate_metadata": [],
}