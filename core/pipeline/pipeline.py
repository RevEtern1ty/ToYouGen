from utils.logger import log
from core.production import (generate_text,fact_check,generate_audio,generate_images,
                             generate_pdf,generate_markdown,validate_topic)

def run(topic: str, mock: bool = False) -> None:
    """
    Main orchestration pipeline.
    Executes all generation steps in correct order.
    """
    log(f"🚀 Pipeline started | Topic={topic} | Mock={mock}")

    validate_topic(topic)
    fact_check(topic, mock=mock)
    generate_text(topic, mock=mock)
    generate_audio(topic, mock=mock)
    generate_images(topic, mock=mock)
    generate_pdf(topic, mock=mock)
    generate_markdown(topic, mock=mock)

    log(f"✅ Pipeline finished | Topic={topic}")
