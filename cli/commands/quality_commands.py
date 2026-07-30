from __future__ import annotations

import json

from core.infrastructure.logging.logger import log


QualityReportService = None


def handle_quality(args) -> int:
    if args.quality_cmd != "report":
        return 2

    report = _quality_report_service().load_quality_report(
        args.topic,
        target=args.target,
        revision_id=args.revision,
    )
    ok = _quality_report_ok(report, strict=bool(args.strict))

    if args.json:
        print(json.dumps({**report, "ok": ok}, ensure_ascii=False, indent=2))
    else:
        _print_quality_report(report, ok)

    return 0 if ok else 2


def _quality_report_service():
    global QualityReportService
    if QualityReportService is None:
        from core.service.quality_report_service import (
            QualityReportService as LoadedQualityReportService,
        )

        QualityReportService = LoadedQualityReportService
    return QualityReportService()


def _quality_report_ok(report: dict, *, strict: bool) -> bool:
    target = report.get("target") or {}
    if target.get("target_kind") == "missing" or target.get("is_stale"):
        return False

    validation = report.get("validation") or {}
    fact_check = report.get("fact_check") or {}
    if not _report_current(validation) or not _report_current(fact_check):
        return False

    validation_report = validation.get("report") or {}
    fact_report = fact_check.get("report") or {}
    if validation_report.get("valid") is not True:
        return False

    status = fact_report.get("status")
    if status == "failed":
        return False
    if strict and status != "passed":
        return False
    return status in {"passed", "warning"}


def _report_current(section: dict) -> bool:
    binding = section.get("binding") or {}
    return bool(section.get("exists") and binding.get("is_current_for_target"))


def _print_quality_report(report: dict, ok: bool) -> None:
    target = report.get("target") or {}
    log(f"Quality report for topic: {report.get('topic')}")
    log(
        "Target: "
        f"{target.get('target_kind')} {target.get('target_id')} "
        f"(stale={target.get('is_stale')})"
    )
    for name in ("validation", "fact_check"):
        section = report.get(name) or {}
        binding = section.get("binding") or {}
        status = "current" if binding.get("is_current_for_target") else "stale"
        exists = "exists" if section.get("exists") else "missing"
        log(f"{name}: {exists}, {status}")
    log(f"Quality status: {'ok' if ok else 'not ok'}")
