"""Locate the first pipeline step whose output needs to be regenerated."""

from core.application.pipeline_operation.health_pipeline import build_health_report
from core.infrastructure.logging.logger import log

PRIORITY = ["missing", "partial", "blocked"]


def resolve_auto_resume_step(topic: str, product: str | None = None) -> str | None:
    data = build_health_report(topic, product=product)

    if "error" in data:
        return None

    steps = data.get("steps", [])

    for priority in PRIORITY:
        for step in steps:
            if step.get("status") == priority:
                return step.get("name")

    log(f"[CHECK] Auto-resume analysis | steps={len(steps)}")

    return None
