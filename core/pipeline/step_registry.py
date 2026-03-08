from core.production import (
    validate_topic,
    fact_check,
    generate_text,
    tts_generate,
    generate_images,
    generate_video,
    generate_shorts,
    generate_metadata,
    generate_markdown,
    generate_pdf,)

"""
Step registry for pipeline.

This module defines logical step groups used by the pipeline engine.
.
"""

# Base content preparation steps
BASE_STEPS = [
    ("validate_topic", validate_topic),
    ("fact_check", fact_check),
    ("generate_text", generate_text),]

# Shared asset generation steps
ASSET_STEPS = [
    ("tts_generate", tts_generate),
    ("generate_images", generate_images),]

# Video product steps
VIDEO_STEPS = [
    ("generate_video", generate_video),
    ("generate_shorts", generate_shorts),
    ("generate_metadata", generate_metadata),]

# Etsy document product steps
ETSY_STEPS = [
    ("generate_markdown", generate_markdown),
    ("generate_pdf", generate_pdf),]