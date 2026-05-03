from __future__ import annotations

import json
from pathlib import Path

from core.production.content.script_fact_check.models import Claim, FactCheckReport


def write_claims(path: Path, claims: list[Claim]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [claim.to_dict() for claim in claims]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def write_fact_report(path: Path, report: FactCheckReport) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path
