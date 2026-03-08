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

def build_pipeline_steps(product: str):
    """
    Build step sequence depending on product type.
    """

    steps = BASE_STEPS + ASSET_STEPS

    if product == "video":
        steps += VIDEO_STEPS

    elif product == "etsy":
        steps += ETSY_STEPS

    elif product == "all":
        steps += VIDEO_STEPS + ETSY_STEPS

    else:
        raise ValueError(f"Unknown product type: {product}")

    return steps