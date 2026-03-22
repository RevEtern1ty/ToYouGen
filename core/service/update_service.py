from core.utils.logger import log
from core.service.clean_service import clean_step_output
from core.pipeline.dependencies import STEP_DEPENDENCIES
from core.pipeline.pipeline import run


def collect_steps_to_clean(step: str) -> list[str]:
    """
    Returns step + all dependent steps (recursive).
    """
    to_clean = set()

    def dfs(s):
        if s in to_clean:
            return
        to_clean.add(s)

        for dep in STEP_DEPENDENCIES.get(s, []):
            dfs(dep)

    dfs(step)
    return list(to_clean)


def update_topic(topic: str,step: str,mock: bool = False,fail_fast: bool = True,):
    log(f"🔄 UPDATE | topic={topic} | step={step}")

    # 1. Collect all affected steps
    steps_to_clean = collect_steps_to_clean(step)

    log(f"🧹 Cleaning steps: {steps_to_clean}")

    # 2. Clean all dependent artifacts
    for s in steps_to_clean:
        clean_step_output(topic, s)

    # 3. Run pipeline from target step
    log(f"🚀 Rebuilding from step: {step}")

    return run(
        topic=topic,
        resume_from=step,
        mock=mock,
        fail_fast=fail_fast,
        product="video",)