"""Display the current state of a topic and its generated outputs."""

from core.infrastructure.logging.logger import log
from core.pipeline.registry.step_registry import pipeline_artifact_keys
from core.service.status_service import get_topic_status


def cmd_status(topic: str) -> None:
    data = get_topic_status(topic)

    log(f"[TOPIC] Topic: {data['topic']}")
    log(f"Status: {data['status']}")
    log(f"Product: {data['product']}")
    log("")

    log("Steps:")

    for step in data["steps"]:
        name = step["name"]
        status = step["status"]

        if status == "done":
            log(f"[OK] {name}")
        elif status == "partial":
            log(f"[ERROR] {name} ({step.get('current')} / {step.get('total')})")
        else:
            log(f"[ERROR] {name}")

    log("")
    log("Artifacts:")

    for key in pipeline_artifact_keys(data["product"]):
        if key in data["artifacts"]:
            log(f"  [OK] {key}")
        else:
            log(f"  [ERROR] {key}")
