"""Ensure quality blockers and overrides apply to the exported revision."""

from types import SimpleNamespace

import pytest

from core.application.export.first_video_export_service import (
    FirstVideoExportService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.export_readiness import (
    ExportReadinessError,
    QualityOverride,
)
from core.domain.quality import (
    ArtifactFactCheckReport,
    ContentQualityReport,
    ValidationReport,
)
from core.production.content.content_quality_analyzer import ANALYZER_VERSION
from core.production.content.script_fact_check.models import (
    FACT_REPORT_SCHEMA_VERSION,
    MATCHER_VERSION,
)
from exceptions.validation import ValidationError


FINAL_SCRIPT = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
REVISION_ID = "revision_current"
CONTENT_SHA256 = "a" * 64
CREATED_AT = "2026-08-01T10:00:00Z"


class _Workspace:
    def __init__(self, payload):
        self.payload = payload

    def get_workspace(self, topic_id):
        assert topic_id == "demo"
        return SimpleNamespace(to_dict=lambda: self.payload)


class _Assets:
    def list_assets(self, topic_id):
        assert topic_id == "demo"
        return {
            "topic_id": topic_id,
            "assets": [
                {
                    "kind": "scene_audio",
                    "scene_id": "scene_001",
                    "readable": True,
                    "media": {"duration_sec": 10},
                },
                {"kind": "scene_image", "scene_id": "scene_001"},
                {"kind": "subtitle"},
                {"kind": "thumbnail"},
            ],
            "youtube_metadata": {
                "title": "Demo",
                "description": "A complete description.",
                "tags": ["demo"],
            },
        }


class _Audio:
    @staticmethod
    def load_manifest(topic_id):
        return {"manifest_id": "audio_manifest"}


class _Visuals:
    @staticmethod
    def load_manifest(topic_id):
        return {
            "manifest_id": "visual_manifest",
            "coverage_ready": True,
            "thumbnail_revision_id": "thumbnail_1",
            "assets": [
                {"scene_id": "scene_001", "slot_kind": "primary"},
            ],
        }


class _Reports:
    def __init__(self, validation=(), fact=(), content=()):
        self.validation = list(validation)
        self.fact = list(fact)
        self.content = list(content)

    def list_validation(self, topic_id, artifact_ref):
        return list(self.validation)

    def list_fact_checks(self, topic_id, artifact_ref):
        return list(self.fact)

    def list_content_quality(self, topic_id, artifact_ref):
        return list(self.content)


def _validation(
    *,
    revision_id=REVISION_ID,
    content_sha256=CONTENT_SHA256,
    status="passed",
):
    return ValidationReport(
        report_id="validation_report",
        topic_id="demo",
        artifact_ref=FINAL_SCRIPT,
        revision_id=revision_id,
        content_sha256=content_sha256,
        validator_version="text-artifact-validator/1",
        created_at=CREATED_AT,
        status=status,
    )


def _fact(
    *,
    revision_id=REVISION_ID,
    content_sha256=CONTENT_SHA256,
    status="passed",
    contradicted=0,
    insufficient=0,
    extraction_suspicious=False,
    validator_version="offline-local-fact-check/2",
):
    return ArtifactFactCheckReport(
        report_id="fact_report",
        topic_id="demo",
        artifact_ref=FINAL_SCRIPT,
        revision_id=revision_id,
        content_sha256=content_sha256,
        validator_version=validator_version,
        created_at=CREATED_AT,
        status=status,
        metrics={
            "claims_checked": 1,
            "supported": 1 if not contradicted and not insufficient else 0,
            "contradicted": contradicted,
            "insufficient": insufficient,
            "not_checkable": 0,
            "extraction_suspicious": extraction_suspicious,
        },
        details={
            "fact_schema_version": FACT_REPORT_SCHEMA_VERSION,
            "matcher_version": MATCHER_VERSION,
            "tokenizer_version": "unicode-words/2",
            "freshness_status": "current",
            "revision_id": revision_id,
            "content_sha256": content_sha256,
            "extraction_metrics": {"suspicious": extraction_suspicious},
        },
    )


def _content(
    *,
    revision_id=REVISION_ID,
    content_sha256=CONTENT_SHA256,
    status="passed",
    warnings=(),
    blockers=(),
    validator_version=ANALYZER_VERSION,
):
    return ContentQualityReport(
        report_id="content_report",
        topic_id="demo",
        artifact_ref=FINAL_SCRIPT,
        revision_id=revision_id,
        content_sha256=content_sha256,
        validator_version=validator_version,
        created_at=CREATED_AT,
        status=status,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
    )


def _workspace():
    return {
        "final_script": {
            "final_script": "Scene 1: Opening\nA complete approved script without placeholders.",
            "summary": {
                "approved_revision_id": REVISION_ID,
                "approved_content_sha256": CONTENT_SHA256,
            },
        },
        "scenes": {
            "scene_plan_summary": {"approved_revision_id": None},
            "scenes": [{"scene": {"id": "scene_001"}}],
        },
        "validation_summary": {"available": True, "stale": False, "status": "passed"},
        "fact_check_summary": {"available": True, "stale": False, "status": "passed"},
        "content_quality_summary": {"available": True, "stale": False, "status": "passed"},
        "context_summary": {"available": True},
        "topic_metadata": {"title": "Demo"},
    }


def _service(tmp_path, reports):
    service = object.__new__(FirstVideoExportService)
    service.data_dir = tmp_path / "data"
    service.output_dir = tmp_path / "output"
    service.exports_dir = tmp_path / "exports"
    service.workspace = _Workspace(_workspace())
    service.assets = _Assets()
    service.audio = _Audio()
    service.visuals = _Visuals()
    service.renders = SimpleNamespace()
    service.reports = reports
    service._approved_final_text = lambda topic_id, workspace: workspace[
        "final_script"
    ]["final_script"]
    service._selected_scenes = lambda topic_id, workspace: {
        "topic": topic_id,
        "scenes": [{"id": "scene_001"}],
    }
    service._versioned_audio_ready = lambda topic_id, manifest, scene_ids: True
    service._current_validated_render = lambda topic_id, revision_id: {
        "revision": {
            "video_revision_id": "video_current",
            "duration_sec": 120.0,
        }
    }
    return service


@pytest.mark.parametrize(
    ("reports", "expected_code"),
    (
        (_Reports(validation=[_validation()], content=[_content()]), "FACT_REPORT_MISSING"),
        (_Reports(validation=[_validation()], fact=[_fact()]), "CONTENT_REPORT_MISSING"),
        (
            _Reports(
                validation=[_validation()],
                fact=[_fact(revision_id="revision_old")],
                content=[_content()],
            ),
            "FACT_REPORT_STALE",
        ),
        (
            _Reports(
                validation=[_validation()],
                fact=[_fact()],
                content=[_content(content_sha256="b" * 64)],
            ),
            "CONTENT_REPORT_STALE",
        ),
    ),
)
def test_export_fails_closed_for_missing_or_stale_reports(
    tmp_path,
    reports,
    expected_code,
):
    service = _service(tmp_path, reports)

    readiness = service.readiness("demo")

    assert readiness["status"] == "NOT_READY"
    assert expected_code in {item["code"] for item in readiness["blockers"]}
    for blocker in readiness["blockers"]:
        assert set(blocker) == {
            "code",
            "stage",
            "severity",
            "message",
            "remediation",
            "artifact_kind",
            "artifact_id",
            "revision_id",
        }


@pytest.mark.parametrize(
    ("fact", "expected_code"),
    (
        (_fact(status="failed", contradicted=1), "FACT_CONTRADICTION"),
        (_fact(status="requires_review", insufficient=1), "FACT_EVIDENCE_INSUFFICIENT"),
        (
            _fact(status="failed", extraction_suspicious=True),
            "FACT_EXTRACTION_SUSPICIOUS",
        ),
        (
            _fact(validator_version="offline-local-fact-check/1"),
            "FACT_REPORT_SCHEMA_UNSUPPORTED",
        ),
    ),
)
def test_export_blocks_unsafe_or_legacy_fact_reports(
    tmp_path,
    fact,
    expected_code,
):
    service = _service(
        tmp_path,
        _Reports(
            validation=[_validation()],
            fact=[fact],
            content=[_content()],
        ),
    )

    readiness = service.readiness("demo")

    assert readiness["status"] == "NOT_READY"
    assert expected_code in {item["code"] for item in readiness["blockers"]}


def test_export_without_warning_approval_returns_machine_readable_contract(tmp_path):
    service = _service(
        tmp_path,
        _Reports(
            validation=[_validation()],
            fact=[_fact()],
            content=[_content(status="warning", warnings=("Review pacing.",))],
        ),
    )

    readiness = service.readiness("demo")
    assert readiness["status"] == "READY_WITH_WARNINGS"
    assert readiness["quality_gate_state"] == "warnings_require_approval"

    with pytest.raises(ExportReadinessError) as raised:
        service.create_export("demo", export_id="blocked_without_override")

    error_contract = raised.value.contract.to_dict()
    assert error_contract["schema_version"] == 1
    assert error_contract["blockers"] == readiness["blockers"]


def test_valid_human_override_is_revision_bound_and_auditable(tmp_path):
    service = _service(
        tmp_path,
        _Reports(
            validation=[_validation()],
            fact=[_fact()],
            content=[_content(status="warning", warnings=("Review pacing.",))],
        ),
    )
    readiness = service.readiness("demo")
    warning_codes = [
        item["code"]
        for item in readiness["blockers"]
        if item["severity"] == "warning"
    ]
    override = {
        "schema_version": 1,
        "reason": "Editorial review accepted the listed pacing warning.",
        "operator_id": "editor@example.test",
        "created_at": "2026-01-01T09:00:00Z",
        "blocker_codes": warning_codes,
        "revision_id": REVISION_ID,
        "scope": "single_export",
    }

    contract = service._readiness_contract(
        "demo",
        quality_override=override,
    ).to_dict()

    assert contract["status"] == "READY_WITH_WARNINGS"
    assert contract["quality_gate_state"] == "passed_with_human_override"
    assert contract["approved_warning_codes"] == warning_codes
    assert contract["quality_override"]["override_id"].startswith(
        "quality_override_"
    )
    assert contract["quality_override"]["operator_id"] == "editor@example.test"


@pytest.mark.parametrize(
    "change",
    (
        {"reason": ""},
        {"revision_id": "revision_wrong"},
        {"schema_version": 99},
    ),
)
def test_malformed_human_override_fails_closed(tmp_path, change):
    base = {
        "schema_version": 1,
        "reason": "Editorial review accepted the listed warning.",
        "operator_id": "editor@example.test",
        "created_at": "2026-01-01T09:00:00Z",
        "blocker_codes": ["CONTENT_QUALITY_WARNINGS"],
        "revision_id": REVISION_ID,
        "scope": "single_export",
    }
    base.update(change)

    with pytest.raises(ValidationError):
        QualityOverride.from_dict(
            base,
            expected_revision_id=REVISION_ID,
            allowed_blocker_codes={"CONTENT_QUALITY_WARNINGS"},
        )
