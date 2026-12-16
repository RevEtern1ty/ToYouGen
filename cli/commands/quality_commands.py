"""Run revision-specific validation and report the freshness of quality checks."""

from __future__ import annotations

import json

from core.application.production import ProductionCommand, ProductionCommandService


def handle_validate_artifact(args) -> int:
    return _execute_quality(
        args,
        "quality.validate_artifact",
    )


def handle_fact_check_artifact(args) -> int:
    return _execute_quality(
        args,
        "quality.fact_check_artifact",
    )


def _execute_quality(args, command_name: str) -> int:
    result = ProductionCommandService().execute(
        ProductionCommand(
            name=command_name,
            topic_id=args.topic,
            payload={
                "artifact_kind": args.artifact_kind,
                "artifact_id": args.artifact_id,
                "revision_id": args.revision,
                "execute": True,
            },
        )
    )
    completed = dict(result.payload)
    print(json.dumps(completed, indent=2))
    return 0 if completed["status"] == "SUCCEEDED" else 2


def handle_quality(args) -> int:
    from core.application.artifacts.export_service import ExportService, FINAL_SCRIPT_REF
    from core.application.quality import QualityActionService
    from core.domain.artifacts.revision import calculate_content_sha256
    from exceptions.validation import ValidationError

    content, kind, target = ExportService().resolve_content(
        args.topic, target=args.target, revision_id=args.revision
    )
    service = QualityActionService()
    if args.quality_cmd == "report":
        checks = [service.validation_status, service.fact_check_status]
    else:
        if kind == "draft":
            raise ValidationError("Quality checks require an immutable revision. Approve the draft first.")
        if args.quality_cmd == "validate":
            service.validate_artifact(args.topic, FINAL_SCRIPT_REF, target)
            checks = [service.validation_status]
        else:
            service.fact_check_artifact(args.topic, FINAL_SCRIPT_REF, target)
            checks = [service.fact_check_status]

    reports = {
        check.__name__.removesuffix("_status"): check(
            args.topic, FINAL_SCRIPT_REF,
            revision_id=target if kind == "revision" else None,
            content_sha256=calculate_content_sha256(content),
        )
        for check in checks
    }
    ok = all(
        item["available"] and not item["stale"] and item["report"]["status"].lower() in {"passed", "pass"}
        for item in reports.values()
    )
    print(json.dumps({"target_id": target, "ok": ok, "reports": reports}, indent=2))
    return 4 if args.strict and not ok else 0
