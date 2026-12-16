"""Track how outputs of one pipeline step affect later steps."""

from core.pipeline.dependencies.dependency_graph import build_dependency_graph
from core.pipeline.dependencies.invalidation import collect_downstream_steps

__all__ = [
    "build_dependency_graph",
    "collect_downstream_steps",
]
