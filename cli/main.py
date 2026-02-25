from core.pipeline.pipeline import run
from exceptions.base import ToYouGenError
from utils.logger import log
from core.topic_registry import list_topics

import sys
import argparse

def main() -> None:
    parser = argparse.ArgumentParser(description="ToYouGen CLI")
    parser.add_argument(
        "topic",
        nargs="?",
        help="Topic id from data/<topic>")

    parser.add_argument(
        "--list",
        action="store_true",
        help="List available topics",
    )

    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run pipeline in mock mode")
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop pipeline on first error")

    args = parser.parse_args()

    #List mode
    if args.list:
        topics = list_topics()
        if not topics:
            log("No topics found.")
            sys.exit(0)

        log("Available topics:")
        for topic_id, meta in topics.items():
            status = meta.get("status", "unknown")
            title = meta.get("title", "")
            log(f"- {topic_id:<12} [{status:<8}] {title}")
        sys.exit(0)

    # Run Mode
    if not args.topic:
        log("❌ Topic is required (or use --list)")
        sys.exit(2)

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