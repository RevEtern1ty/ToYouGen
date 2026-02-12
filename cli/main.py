from core import pipeline
import os

def run_pipeline(topic: str, mock: bool = False):

     # Checking that output and topic folders exist
    os.makedirs("output", exist_ok=True)
    os.makedirs(os.path.join("output", topic), exist_ok=True)

    pipeline.validate_topic_structure(topic)
    pipeline.generate_script(topic, mock=mock)
    pipeline.validate_facts(topic, mock=mock)
    pipeline.generate_audio(topic, mock=mock)
    pipeline.generate_images(topic, mock=mock)
    pipeline.generate_pdf(topic)
    pipeline.generate_markdown(topic)
    pipeline.summarize_result(topic)
