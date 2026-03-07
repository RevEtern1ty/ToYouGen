from utils.logger import log
from exceptions.base import ToYouGenError

from time import time
from typing import Callable
from core.paths import OUTPUT_DIR

from core.topic_registry import update_status
from core.pipeline.result import StepResult, PipelineResult
from core.production import (generate_text,fact_check,generate_images,
                             generate_pdf,generate_markdown,validate_topic,tts_generate)

def run_step(name: str,fn: Callable[..., dict | None],*,topic: str,
              mock: bool,fail_fast: bool,result: PipelineResult,) -> None:

    start = time()

    try:
        artifacts = fn(topic, mock=mock) or {}


        duration = time() - start

        result.add(
            StepResult(
                name=name,
                success=True,
                duration_sec=duration,
                message="done",artifacts=artifacts,))
        log(f"✅ Step OK | {name} | {duration:.2f}s")

    except ToYouGenError as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="controlled error",
            )
        )
        log(f"❌ Step FAIL | {name} | {duration:.2f}s | {e}")
        if fail_fast:
            raise

    except Exception as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="unexpected error",
            )
        )
        log(f"💥 Step CRASH | {name} | {duration:.2f}s | {e}")
        if fail_fast:
            raise


def run(topic: str, mock: bool = False, *, fail_fast: bool = True) -> PipelineResult:
    mode = "MOCK" if mock else "REAL"
    pr = PipelineResult(topic=topic, mode=mode)
    """
    Main orchestration pipeline.
    Executes all generation steps in correct order.
    """
    log(f"🚀 Pipeline started | Topic={topic} | Mock={mock}")

    update_status(topic, "processing")

    steps = [
        ("validate_topic", validate_topic),
        ("fact_check", fact_check),
        ("generate_text", generate_text),
        ("tts_generate", tts_generate),
        ("generate_images", generate_images),
        ("generate_pdf", generate_pdf),
        ("generate_markdown", generate_markdown),]

    for name, fn in steps:
        run_step(name,fn,topic=topic,mock=mock,fail_fast=fail_fast,result=pr,)

    pr.finished_at = time()

    result_path = pr.save(OUTPUT_DIR / topic)
    log(f"📦 Pipeline result saved | Path={result_path}")

    if pr.is_success():
        update_status(topic, "assets_ready")
    else:
        update_status(topic, "error")

    log(f"✅ Pipeline finished | Success={pr.is_success()} | Total={pr.total_duration_sec():.2f}s")
    for line in pr.summary_lines():
        log(f"📌 {line}")

    return pr

