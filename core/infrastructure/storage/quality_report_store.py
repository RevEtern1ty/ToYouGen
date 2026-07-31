from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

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
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


ReportKind = Literal["validation", "fact_check", "content_quality"]
QualityReport = (
    ValidationReport | ArtifactFactCheckReport | ContentQualityReport
)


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
        root = self._kind_root(
            report_kind,
            topic_id,
            artifact_ref,
        )
        if not root.exists():
            return []
        reports: list[QualityReport] = []
        for revision_dir in sorted(root.iterdir()):
            if not revision_dir.is_dir():
                continue
            for path in sorted(revision_dir.glob("*.json")):
                data = read_json(path)
                if report_kind == "validation":
                    reports.append(ValidationReport.from_dict(data))
                elif report_kind == "fact_check":
                    reports.append(ArtifactFactCheckReport.from_dict(data))
                else:
                    reports.append(ContentQualityReport.from_dict(data))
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
            self._kind_root(report_kind, topic_id, artifact_ref)
            / revision_id
            / f"{report_id}.json",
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
