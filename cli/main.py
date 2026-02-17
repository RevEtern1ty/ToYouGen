from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from utils.logger import log
import sys

def main():
    topic = "test_topic"
    mock = True

    try:
        run(topic, mock=mock)
    except  ToYouGenError as e:
        log(f"❌ Pipeline failed: {e}")
        sys.exit(2)
    except Exception as e:
        log(f"💥 Unexpected error: {e}")
        raise

if __name__ == "__main__":
    main()