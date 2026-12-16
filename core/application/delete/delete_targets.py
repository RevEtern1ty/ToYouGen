"""Resolve named deletion targets to their project files."""

from core.pipeline.artifacts import STEP_ARTIFACT_TARGETS


STEP_DELETE_TARGETS = {
    step: list(targets)
    for step, targets in STEP_ARTIFACT_TARGETS.items()
}

LOCKS_FILE_NAME = ".locks.json"
PIPELINE_RESULT_FILE_NAME = "pipeline_result.json"

__all__ = [
    "LOCKS_FILE_NAME",
    "PIPELINE_RESULT_FILE_NAME",
    "STEP_DELETE_TARGETS",
]
