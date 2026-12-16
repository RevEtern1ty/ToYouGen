"""Collect downstream steps affected by a changed input."""

def collect_downstream_steps(graph: dict[str, list[str]], target_step: str) -> set[str]:
    """
    Find all steps that depend on target_step (recursively)
    """
    affected = set()

    def dfs(step):
        for s, deps in graph.items():
            if step in deps and s not in affected:
                affected.add(s)
                dfs(s)

    dfs(target_step)
    return affected