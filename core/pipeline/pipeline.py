from utils.logger import log
from exceptions.base import ToYouGenError

from time import time
from typing import Callable
from core.paths import OUTPUT_DIR

from core.topic_registry import update_status
from core.pipeline.result import StepResult, PipelineResult
from core.pipeline.step_registry import (BASE_STEPS,VIDEO_STEPS,ASSET_STEPS,)

def run_step(name: str,fn: Callable[..., dict | None],*,topic: str,
              mock: bool,fail_fast: bool,result: PipelineResult,) -> None:

    """
    Execute one pipeline step and capture result metadata.
    """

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


def build_video_pipeline_steps() -> list[tuple[str, Callable[..., dict | None]]]:
    """
    Build the default step sequence for video content generation.
    """
    return BASE_STEPS + ASSET_STEPS + VIDEO_STEPS


def run(topic: str, mock: bool = False, *, fail_fast: bool = True) -> PipelineResult:
    """
    Main orchestration pipeline.
    Executes all generation steps in correct order.
    """
    mode = "MOCK" if mock else "REAL"
    pr = PipelineResult(topic=topic, mode=mode)

    log(f"🚀 Pipeline started | Topic={topic} | Mock={mock}")

    update_status(topic, "processing")

    steps = build_video_pipeline_steps()

    for name, fn in steps:
        run_step(name,fn,topic=topic,mock=mock,fail_fast=fail_fast,result=pr,)

    pr.finished_at = time()

    result_path = pr.save(OUTPUT_DIR / topic)
    log(f"📦 Pipeline result saved | Path={result_path}")

    if pr.is_success():
        update_status(topic, "video_ready")
    else:
        update_status(topic, "error")

    log(f"✅ Pipeline finished | Success={pr.is_success()} | Total={pr.total_duration_sec():.2f}s")
    for line in pr.summary_lines():
        log(f"📌 {line}")

    return pr

