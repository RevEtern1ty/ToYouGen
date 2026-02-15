from utils.logger import log
from core.production import (generate_text,fact_check,generate_audio,generate_images,generate_pdf,generate_markdown,)

import os

# Validates that the topic folder and required files exist
def validate_topic_structure(topic: str):
    log(f"📁 Validating topic structure for: {topic}")
    path = os.path.join("data", topic)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing topic folder: {path}")

# Generates the script or raw text content for the topic
def generate_script_step(topic: str, mock: bool = False):
    log(f"📝 Generating script for: {topic} | Mock: {mock}")
    generate_text(topic, mock=mock)


# Validates facts using internal or external sources
def validate_facts_step(topic: str, mock: bool = False):
    log(f"🔍 Validating facts for: {topic} | Mock: {mock}")
    fact_check(topic, mock=mock)

# Generates audio narration via ElevenLabs
def generate_audio_step(topic: str, mock: bool = False):
    log(f"🔊 Generating audio for: {topic} | Mock: {mock}")
    generate_audio(topic, mock=mock)

# Generates AI visual scenes based on chapter prompts
def generate_images_step(topic: str, mock: bool = False):
    log(f"🖼 Generating images for: {topic} | Mock: {mock}")
    generate_images(topic, mock=mock)


# Generates a styled PDF of the script
def generate_pdf_step(topic: str, mock: bool = False):
    log(f"📄 Generating PDF for: {topic} | Mock: {mock}")
    generate_pdf(topic, mock=mock)

# Generates Markdown output for listings (Etsy)
def generate_markdown_step(topic: str, mock: bool = False):
    log(f"📝 Generating markdown for: {topic} | Mock: {mock}")
    generate_markdown(topic, mock=mock)

# Displays or logs the final pipeline results
def summarize_result(topic: str):
    log(f"✅ Pipeline complete for topic: {topic}")
