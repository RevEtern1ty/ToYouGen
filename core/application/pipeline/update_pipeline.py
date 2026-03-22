from core.infrastructure.logging.logger import log
from core.application.pipeline.clean_pipeline import clean_step_output
from core.pipeline.dependencies import STEP_DEPENDENCIES
from core.pipeline.pipeline import run
from core.pipeline.dependency_graph import build_dependency_graph
from core.pipeline.invalidation import collect_downstream_steps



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


def update_topic(topic: str,step: str,mock: bool = False,fail_fast: bool = True,product: str = "video"):
    log(f"🔄 UPDATE | topic={topic} | step={step}")

    graph = build_dependency_graph(product)

    affected = collect_downstream_steps(graph, step)

    steps_to_clean = {step} | affected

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