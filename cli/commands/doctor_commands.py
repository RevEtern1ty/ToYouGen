from core.infrastructure.logging.logger import log
from core.service.environment_service import build_environment_report


def handle_doctor(args=None) -> int:
    report = build_environment_report()

    log("Environment doctor")
    log(f"Python executable: {report['python_executable']}")
    for check in report["checks"]:
        log(f"[{check['status'].upper()}] {check['name']}: {check['message']}")
        if check.get("remediation"):
            log(f"  fix: {check['remediation']}")

    return 0 if report["ok"] else 2
