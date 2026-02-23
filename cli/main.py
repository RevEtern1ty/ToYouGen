from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from utils.logger import log

import sys
import argparse

def main() -> None:
    parser = argparse.ArgumentParser(description="Run ToYouGen pipeline")
    parser.add_argument(
        "topic",
        help="Topic id from data/<topic>")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run pipeline in mock mode")
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop pipeline on first error")

    args = parser.parse_args()

    try:
        pr = run(
            topic=args.topic,
            mock=args.mock,
            fail_fast=args.fail_fast,)

        # Exit code policy
        sys.exit(0 if pr.is_success() else 2)

    except ToYouGenError as e:
        log(f"❌ Pipeline failed (controlled): {e}")
        sys.exit(getattr(e, "exit_code", 2))

    except Exception as e:
        log(f"💥 Unexpected error: {e}")
        raise

if __name__ == "__main__":
    main()