from utils.logger import log
import os

# Validates that the topic folder and required files exist
def validate_topic_structure(topic: str):
    log(f"📁 Validating topic structure for: {topic}")
    path = os.path.join("data", topic)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing topic folder: {path}")

# Generates the script or raw text content for the topic
def generate_script(topic: str, mock: bool = False):
    log(f"📝 Generating script for: {topic} | Mock: {mock}")
    if not mock:
        from core.production.generate_text import run
        run(topic, mock=mock)

# Validates facts using internal or external sources
def validate_facts(topic: str, mock: bool = False):
    log(f"🔍 Validating facts for: {topic} | Mock: {mock}")
    if not mock:
        from core.production.fact_check import run
        run(topic, mock=mock)

# Generates audio narration via ElevenLabs
def generate_audio(topic: str, mock: bool = False):
    log(f"🔊 Generating audio for: {topic} | Mock: {mock}")
    if not mock:
        from core.production.tts_generate import run
        run(topic, mock=mock)

# Generates AI visual scenes based on chapter prompts
def generate_images(topic: str, mock: bool = False):
    log(f"🖼 Generating images for: {topic} | Mock: {mock}")
    if not mock:
        from core.production.generate_images import run
        run(topic, mock=mock)

# Generates a styled PDF of the script
def generate_pdf(topic: str, mock: bool = False):
    log(f"📄 Generating PDF for: {topic} | Mock: {mock}")
    from core.production.generate_pdf import run
    run(topic, mock=mock)

# Generates Markdown output for listings (Etsy)
def generate_markdown(topic: str, mock: bool = False):
    log(f"📝 Generating markdown for: {topic} | Mock: {mock}")
    from core.production.generate_markdown import run
    run(topic, mock=mock)

# Displays or logs the final pipeline results
def summarize_result(topic: str):
    log(f"✅ Pipeline complete for topic: {topic}")
