from core.infrastructure.logging.logger import log
from core.application.pipeline_operation.clean_pipeline import clean_step_output
from core.pipeline.dependencies import STEP_DEPENDENCIES
from core.pipeline.pipeline import run
from core.pipeline.dependencies.dependency_graph import build_dependency_graph
from core.pipeline.dependencies.invalidation import collect_downstream_steps
from core.pipeline.artifacts.artifact_map import ARTIFACT_TO_STEP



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

def update_artifact(topic: str,artifact: str,
    *,mock: bool = False,product: str = "video",):

    log(f"🔄 UPDATE | topic={topic} | artifact={artifact}")

    if artifact not in ARTIFACT_TO_STEP:
        raise ValueError(f"Unknown artifact: {artifact}")

    step = ARTIFACT_TO_STEP[artifact]

    graph = build_dependency_graph(product)

    downstream = collect_downstream_steps(graph, step)

    steps_to_clean = {step} | downstream

    log(f"🧹 Steps to clean: {steps_to_clean}")

    for s in steps_to_clean:
        clean_step_output(topic, s)

    log(f"🚀 Rebuilding from: {step}")

    return run(
        topic=topic,
        resume_from=step,
        mock=mock,
        product=product,)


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