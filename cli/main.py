from core import pipeline

def main():
    topic = "test_topic"
    mock = True

    pipeline.validate_topic_structure(topic)
    pipeline.generate_script(topic, mock=mock)
    pipeline.validate_facts(topic, mock=mock)
    pipeline.generate_audio(topic, mock=mock)
    pipeline.generate_images(topic, mock=mock)
    pipeline.generate_pdf(topic, mock=mock)
    pipeline.generate_markdown(topic, mock=mock)
    pipeline.summarize_result(topic)

    if __name__ == "__main__":
        main()