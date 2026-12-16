"""Build step dependencies from declared inputs and outputs."""

from core.pipeline.registry.step_registry import build_pipeline_steps


def build_dependency_graph(product: str) -> dict[str, list[str]]:
    steps = build_pipeline_steps(product)

    graph = {}

    for step in steps:
        graph[step.name] = step.depends_on or []

    return graph