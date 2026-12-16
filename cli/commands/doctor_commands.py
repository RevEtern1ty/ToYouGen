"""Report environment readiness and return strict diagnostic exit codes."""

import json

from core.infrastructure.logging.logger import log
from core.service.environment_service import build_environment_report


def handle_doctor(args=None) -> int:
    report = build_environment_report()
    strict = bool(getattr(args, "strict", False))
    strict_ok = report["ok"] and not any(
        check["status"] != "ok" for check in report["checks"]
    )
    report["strict"] = strict
    report["strict_ok"] = strict_ok

    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if (strict_ok if strict else report["ok"]) else 2

    log("Environment doctor")
    log(f"Python executable: {report['python_executable']}")
    for check in report["checks"]:
        log(f"[{check['status'].upper()}] {check['name']}: {check['message']}")
        if check.get("remediation"):
            log(f"  fix: {check['remediation']}")

    if strict and not strict_ok:
        log("[ERROR] Strict doctor failed because warnings are not allowed")

    return 0 if (strict_ok if strict else report["ok"]) else 2
