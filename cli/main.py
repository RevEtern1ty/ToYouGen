from core import pipeline

def run_pipeline(topic: str, mock: bool = False):
    pipeline.validate_topic_structure(topic)
    pipeline.generate_script(topic, mock=mock)
    pipeline.validate_facts(topic, mock=mock)
    pipeline.generate_audio(topic, mock=mock)
    pipeline.generate_images(topic, mock=mock)
    pipeline.generate_pdf(topic)
    pipeline.generate_markdown(topic)
    pipeline.summarize_result(topic)
