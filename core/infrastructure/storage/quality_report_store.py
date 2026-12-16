"""Persist validation and source checks for specific revisions."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactRef
from core.domain.quality import (
    ArtifactFactCheckReport,
    ContentQualityReport,
    ValidationReport,
)
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.path_policy import ShortIdAllocator
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


ReportKind = Literal["validation", "fact_check", "content_quality"]
QualityReport = (
    ValidationReport | ArtifactFactCheckReport | ContentQualityReport
)

_SHORT_IDS = ShortIdAllocator()
_ARTIFACT_CODES = {
    "outline": "o",
    "scene_plan": "p",
    "scene": "s",
    "scene_script": "x",
    "final_script": "f",
}
_REPORT_CODES = {
    "validation": "v",
    "fact_check": "f",
    "content_quality": "c",
}


class QualityReportStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )

    def save_validation(self, report: ValidationReport) -> Path:
        return self._save("validation", report)

    def save_fact_check(
        self,
        report: ArtifactFactCheckReport,
    ) -> Path:
        return self._save("fact_check", report)

    def save_content_quality(
        self,
        report: ContentQualityReport,
    ) -> Path:
        return self._save("content_quality", report)

    def list_validation(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[ValidationReport]:
        return [
            report
            for report in self._list(
                "validation",
                topic_id,
                artifact_ref,
            )
            if isinstance(report, ValidationReport)
        ]

    def list_fact_checks(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactFactCheckReport]:
        return [
            report
            for report in self._list(
                "fact_check",
                topic_id,
                artifact_ref,
            )
            if isinstance(report, ArtifactFactCheckReport)
        ]

    def list_content_quality(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[ContentQualityReport]:
        return [
            report
            for report in self._list(
                "content_quality",
                topic_id,
                artifact_ref,
            )
            if isinstance(report, ContentQualityReport)
        ]

    def _save(
        self,
        report_kind: ReportKind,
        report: QualityReport,
    ) -> Path:
        path = self._report_path(
            report_kind,
            report.topic_id,
            report.artifact_ref,
            report.revision_id,
            report.report_id,
        )
        if path.exists():
            raise FileExistsError(
                f"quality report already exists: {report.report_id}"
            )
        return atomic_write_json(path, report.to_dict())

    def _list(
        self,
        report_kind: ReportKind,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[QualityReport]:
        roots = self._kind_roots(report_kind, topic_id, artifact_ref)
        reports: list[QualityReport] = []
        seen: set[str] = set()
        for root in roots:
            if not root.exists():
                continue
            for revision_dir in sorted(root.iterdir()):
                if not revision_dir.is_dir():
                    continue
                for path in sorted(revision_dir.glob("*.json")):
                    data = read_json(path)
                    if report_kind == "validation":
                        report = ValidationReport.from_dict(data)
                    elif report_kind == "fact_check":
                        report = ArtifactFactCheckReport.from_dict(data)
                    else:
                        report = ContentQualityReport.from_dict(data)
                    if report.report_id not in seen:
                        reports.append(report)
                        seen.add(report.report_id)
        return sorted(
            reports,
            key=lambda report: (report.created_at, report.report_id),
        )

    def _report_path(
        self,
        report_kind: ReportKind,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        report_id: str,
    ) -> Path:
        artifact_paths.validate_storage_id(revision_id, "revision_id")
        artifact_paths.validate_storage_id(report_id, "report_id")
        return ensure_within_root(
            self._compact_kind_root(report_kind, topic_id, artifact_ref)
            / _SHORT_IDS.allocate(revision_id, prefix="v")
            / f"{_SHORT_IDS.allocate(report_id, prefix='r')}.json",
            self.output_dir,
        )

    def _kind_roots(
        self,
        report_kind: ReportKind,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> tuple[Path, ...]:
        return (
            self._compact_kind_root(report_kind, topic_id, artifact_ref),
            self._kind_root(report_kind, topic_id, artifact_ref),
        )

    def _compact_kind_root(
        self,
        report_kind: ReportKind,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> Path:
        validate_topic_id(topic_id)
        if report_kind not in _REPORT_CODES:
            raise ValidationError("unsupported quality report kind")
        kind_value = artifact_ref.kind.value
        item = (
            _SHORT_IDS.allocate(artifact_ref.item_id, prefix="i")
            if artifact_ref.item_id is not None
            else "_"
        )
        return ensure_within_root(
            self.output_dir
            / topic_id
            / ".q"
            / _ARTIFACT_CODES[kind_value]
            / item
            / _REPORT_CODES[report_kind],
            self.output_dir,
        )

    def _kind_root(
        self,
        report_kind: ReportKind,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> Path:
        validate_topic_id(topic_id)
        if report_kind not in {
            "validation",
            "fact_check",
            "content_quality",
        }:
            raise ValidationError("unsupported quality report kind")
        artifact_root = artifact_paths.artifact_root(
            self.output_dir,
            topic_id,
            artifact_ref,
        )
        return ensure_within_root(
            artifact_root / "quality" / report_kind,
            self.output_dir,
        )
