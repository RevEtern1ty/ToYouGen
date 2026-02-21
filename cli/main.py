from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from utils.logger import log
import sys

def main() -> None:
    topic = "test_topic"
    mock = True

    try:
        pr = run(topic, mock=mock, fail_fast=True)

        # Exit code policy
        if pr.is_success():
            sys.exit(0)
        else:
            sys.exit(2)

    except ToYouGenError as e:
        log(f"❌ Pipeline failed (controlled): {e}")
        sys.exit(getattr(e, "exit_code", 2))

    except Exception as e:
        log(f"💥 Unexpected error: {e}")
        raise

if __name__ == "__main__":
    main()