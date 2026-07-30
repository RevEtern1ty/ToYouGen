import hashlib
import json

import cli.commands.quality_commands as quality_commands
from cli.commands.quality_commands import handle_quality
from cli.parser import build_parser
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.service.quality_report_service import QualityReportService


def test_quality_report_service_binds_reports_to_current_final_script_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_base",
    ).create_revision("demo", ref, "base script text")
    draft_text = "draft script text with enough substance"
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content=draft_text,
    )
    report_hash = _text_sha256(draft_text)
    topic_dir = output_dir / "demo"
    _write_json(topic_dir / "script_validation.json", {"valid": True, "script_sha256": report_hash})
    _write_json(topic_dir / "script_fact_report.json", {"status": "passed", "script_sha256": report_hash})

    report = QualityReportService(
        output_dir,
        revision_store=revision_store,
        draft_store=draft_store,
    ).load_quality_report("demo")

    assert report["target"]["target_kind"] == "draft"
    assert report["target"]["target_id"] == "draft_current"
    assert report["target"]["target_script_sha256"] == report_hash
    assert report["validation"]["binding"]["is_current_for_target"] is True
    assert report["fact_check"]["binding"]["is_current_for_target"] is True


def test_quality_report_service_marks_stale_reports_against_target_hash(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_current",
    ).create_revision("demo", ref, "current script text")
    topic_dir = output_dir / "demo"
    _write_json(
        topic_dir / "script_validation.json",
        {"valid": True, "script_sha256": _text_sha256("old script text")},
    )

    report = QualityReportService(
        output_dir,
        revision_store=revision_store,
    ).load_quality_report("demo", target="latest")

    assert report["target"]["target_kind"] == "revision"
    assert report["validation"]["exists"] is True
    assert report["validation"]["binding"]["is_current_for_target"] is False
    assert report["fact_check"]["exists"] is False


def test_quality_cli_json_reports_ok_for_current_passed_report(monkeypatch, capsys):
    monkeypatch.setattr(
        quality_commands,
        "QualityReportService",
        lambda: _FakeQualityReportService(_quality_report(status="passed")),
    )

    args = build_parser().parse_args(["quality", "report", "demo", "--json"])
    assert handle_quality(args) == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["ok"] is True
    assert payload["topic"] == "demo"


def test_quality_cli_strict_fails_warning_report(monkeypatch, capsys):
    monkeypatch.setattr(
        quality_commands,
        "QualityReportService",
        lambda: _FakeQualityReportService(_quality_report(status="warning")),
    )

    args = build_parser().parse_args(["quality", "report", "demo", "--json", "--strict"])
    assert handle_quality(args) == 2
    payload = json.loads(capsys.readouterr().out)

    assert payload["ok"] is False
    assert payload["fact_check"]["report"]["status"] == "warning"


def _text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _quality_report(*, status: str):
    return {
        "topic": "demo",
        "target": {
            "target_kind": "revision",
            "target_id": "rev_final",
            "is_stale": False,
        },
        "validation": {
            "exists": True,
            "report": {"valid": True},
            "binding": {"is_current_for_target": True},
        },
        "fact_check": {
            "exists": True,
            "report": {"status": status},
            "binding": {"is_current_for_target": True},
        },
    }


class _FakeQualityReportService:
    def __init__(self, report):
        self.report = report

    def load_quality_report(self, topic, *, target=None, revision_id=None):
        return {**self.report, "topic": topic}
