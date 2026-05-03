from core.infrastructure.logging.logger import log
from core.pipeline.artifacts import EXPECTED_ARTIFACTS
from core.service.status_service import get_topic_status


def cmd_status(topic: str) -> None:

    try:
        data = get_topic_status(topic)
    except ValueError as e:
        log(str(e))
        return

    log(f"📌 Topic: {data['topic']}")
    log(f"Status: {data['status']}")
    log("")

    log("Steps:")

    for step in data["steps"]:
        name = step["name"]
        status = step["status"]

        if status == "done":
            log(f"✔ {name}")
        elif status == "partial":
            log(f"✖ {name} ({step.get('generated')} / {step.get('total')})")
        else:
            log(f"✖ {name}")

    log("")
    log("Artifacts:")

    for key in EXPECTED_ARTIFACTS:
        if key in data["artifacts"]:
            log(f"  ✔ {key}")
        else:
            log(f"  ✖ {key}")
