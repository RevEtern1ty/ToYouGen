from core import pipeline
from exceptions.base import ToYouGenError
from utils.logger import log
import sys

def main():
    topic = "test_topic"
    mock = True

    try:
        pipeline.validate_topic_structure(topic)
        pipeline.validate_facts(topic, mock=mock)
        pipeline.generate_script(topic, mock=mock)
        pipeline.generate_audio(topic, mock=mock)
        pipeline.generate_images(topic, mock=mock)
        pipeline.generate_pdf(topic, mock=mock)
        pipeline.generate_markdown(topic, mock=mock)
        pipeline.summarize_result(topic)
    except  ToYouGenError as e:
        log(f"❌ Pipeline failed: {e}")
        sys.exit(2)
    except Exception as e:
        log(f"💥 Unexpected error: {e}")
        raise

if __name__ == "__main__":
    main()