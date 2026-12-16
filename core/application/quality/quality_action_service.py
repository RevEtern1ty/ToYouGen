"""Validate scripts, compare claims with sources and detect outdated reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
)
from core.domain.artifacts.stale import StaleReason
from core.domain.quality import (
    ArtifactFactCheckReport,
    ContentQualityReport,
    ValidationReport,
)
from core.domain.editorial import (
    EditorialChecklistItem,
    EditorialReview,
    EditorialRubric,
)
from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.editorial_review_store import (
    EditorialReviewStore,
)
from core.infrastructure.storage.quality_report_store import (
    QualityReportStore,
)
from core.infrastructure.storage.source_store import SourceStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.script_fact_check.fact_check_script import (
    _build_report,
)
from core.production.content.script_fact_check.claim_extractor import (
    extract_claims,
)
from core.production.content.script_fact_check.evidence_matcher import (
    match_claim_to_evidence,
)
from core.production.content.script_fact_check.local_source_loader import (
    load_local_sources,
)
from core.production.content.text_generation.models import (
    OutlineDocument,
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.validators import (
    validate_assembled_script,
    validate_outline,
    validate_scene_scripts,
    validate_scenes,
)
from core.production.content.content_quality_analyzer import (
    ANALYZER_VERSION,
    analyze_content_quality,
)
from core.production.content.validate_script import MIN_SCRIPT_CHARS
from exceptions.validation import ValidationError


VALIDATOR_VERSION = "text-artifact-validator/1"
FACT_CHECKER_VERSION = "offline-local-fact-check/2"


class QualityActionService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        report_store: QualityReportStore | None = None,
        approval_store: ApprovalStore | None = None,
        editorial_review_store: EditorialReviewStore | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.revision_store = revision_store or RevisionStore(
            self.output_dir
        )
        self.report_store = report_store or QualityReportStore(
            self.output_dir
        )
        self.approval_store = approval_store or ApprovalStore(self.output_dir)
        self.editorial_review_store = (
            editorial_review_store or EditorialReviewStore(self.output_dir)
        )

    def validate_artifact(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ValidationReport:
        revision = self._revision(topic_id, artifact_ref, revision_id)
        errors: list[str] = []
        warnings: list[str] = []
        metrics = _content_metrics(revision.content)
        try:
            _validate_revision_content(revision)
        except ValidationError as exc:
            errors.append(str(exc))
        report = ValidationReport(
            report_id=_report_id("validation"),
            topic_id=topic_id,
            artifact_ref=artifact_ref,
            revision_id=revision.revision_id,
            content_sha256=revision.content_sha256,
            validator_version=VALIDATOR_VERSION,
            created_at=_timestamp(),
            status="failed" if errors else "passed",
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics=metrics,
        )
        self.report_store.save_validation(report)
        return report

    def fact_check_artifact(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ArtifactFactCheckReport:
        revision = self._revision(topic_id, artifact_ref, revision_id)
        text = _content_text(revision.content)
        config = load_generation_config(self.data_dir / topic_id)
        claims = extract_claims(text, language=config.script.language)
        evidence = load_local_sources(
            topic_id,
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            include_output_facts=False,
        )
        results = [
            match_claim_to_evidence(claim, evidence)
            for claim in claims
        ]
        report = _build_report(
            topic=topic_id,
            script_sha256=revision.content_sha256,
            claims_checked=len(claims),
            results=results,
            evidence_count=len(evidence),
            evidence_source_types=sorted(
                {item.source_type for item in evidence}
            ),
            script_text=text,
            claims=claims,
            language=config.script.language,
            revision_id=revision.revision_id,
        )
        metrics = {
            "claims_checked": report.claims_checked,
            "supported": report.supported,
            "insufficient": report.insufficient,
            "contradicted": report.contradicted,
            "not_checkable": report.not_checkable,
            "evidence_count": report.evidence_count,
            "extraction_suspicious": report.extraction_metrics.get(
                "suspicious",
                False,
            ),
            "extraction": dict(report.extraction_metrics),
        }
        bound = ArtifactFactCheckReport(
            report_id=_report_id("fact"),
            topic_id=topic_id,
            artifact_ref=artifact_ref,
            revision_id=revision.revision_id,
            content_sha256=revision.content_sha256,
            validator_version=FACT_CHECKER_VERSION,
            created_at=_timestamp(),
            status=report.status,
            errors=tuple(report.errors),
            warnings=tuple(report.warnings),
            metrics=metrics,
            details={
                "fact_schema_version": report.schema_version,
                "matcher_version": report.matcher_version,
                "tokenizer_version": report.tokenizer_version,
                "language": report.language,
                "freshness_status": report.freshness_status,
                "artifact_kind": report.artifact_kind,
                "artifact_id": report.artifact_id,
                "revision_id": report.revision_id,
                "content_sha256": report.content_sha256,
                "verification_scope": report.verification_scope,
                "internet_verification_performed": (
                    report.internet_verification_performed
                ),
                "evidence_source_types": report.evidence_source_types,
                "limitations": report.limitations,
                "results": [
                    result.to_dict() for result in report.results
                ],
                "claims": [claim.to_dict() for claim in claims],
                "blockers": [item.to_dict() for item in report.blockers],
                "extraction_metrics": dict(report.extraction_metrics),
            },
        )
        self.report_store.save_fact_check(bound)
        return bound

    def analyze_content_quality(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ContentQualityReport:
        revision = self._revision(topic_id, artifact_ref, revision_id)
        text = _quality_text(revision)
        config = load_generation_config(self.data_dir / topic_id)
        evidence = load_local_sources(
            topic_id,
            data_dir=self.data_dir,
            output_dir=self.output_dir,
            include_output_facts=False,
        )
        source_store = SourceStore(self.data_dir)
        valid_source_ids = {
            source.source_id
            for source in source_store.list(topic_id)
            if source.enabled
        }
        story_plan, story_beats = self._approved_story_context(topic_id)
        analysis = analyze_content_quality(
            text,
            config=config.script.quality,
            target_duration_sec=config.script.target_duration_sec,
            scene_mode=config.script.scene_mode,
            fixed_scene_count=config.script.fixed_scene_count,
            max_scenes=config.script.max_scenes,
            evidence_items=evidence,
            valid_source_ids=valid_source_ids,
            locale=config.script.language,
            story_plan=story_plan,
            story_beats=story_beats,
        )
        report = ContentQualityReport(
            report_id=_report_id("content"),
            topic_id=topic_id,
            artifact_ref=artifact_ref,
            revision_id=revision.revision_id,
            content_sha256=revision.content_sha256,
            validator_version=ANALYZER_VERSION,
            created_at=_timestamp(),
            status=analysis.status,
            blockers=analysis.blockers,
            warnings=analysis.warnings,
            metrics=analysis.metrics,
            recommendations=analysis.recommendations,
            evidence=analysis.evidence,
            unresolved_claims=analysis.unresolved_claims,
            editorial_rubric=analysis.editorial_rubric,
            source_anchors=analysis.source_anchors,
        )
        self.report_store.save_content_quality(report)
        return report

    def _approved_story_context(
        self,
        topic_id: str,
    ) -> tuple[dict[str, Any] | None, tuple[dict[str, Any], ...]]:
        outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
        scene_plan_ref = ArtifactRef(ArtifactKind.SCENE_PLAN)
        story_plan: dict[str, Any] | None = None
        beats: list[dict[str, Any]] = []
        outline_path = self.approval_store.approval_path(topic_id, outline_ref)
        if outline_path.is_file():
            approval = self.approval_store.load_approval(topic_id, outline_ref)
            revision = self.revision_store.load_revision(
                topic_id,
                outline_ref,
                approval.approved_revision_id,
            )
            if isinstance(revision.content, dict) and isinstance(
                revision.content.get("story_plan"),
                dict,
            ):
                story_plan = dict(revision.content["story_plan"])
        scene_path = self.approval_store.approval_path(topic_id, scene_plan_ref)
        if scene_path.is_file():
            approval = self.approval_store.load_approval(topic_id, scene_plan_ref)
            revision = self.revision_store.load_revision(
                topic_id,
                scene_plan_ref,
                approval.approved_revision_id,
            )
            scenes = (
                revision.content.get("scenes")
                if isinstance(revision.content, dict)
                else None
            )
            if isinstance(scenes, list):
                for scene in scenes:
                    scene_beats = (
                        scene.get("beats") if isinstance(scene, dict) else None
                    )
                    if isinstance(scene_beats, list):
                        beats.extend(
                            dict(beat)
                            for beat in scene_beats
                            if isinstance(beat, dict)
                        )
        return story_plan, tuple(beats)

    def validation_status(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        *,
        revision_id: str | None,
        content_sha256: str | None,
    ) -> dict[str, Any]:
        return self._status(
            self.report_store.list_validation(
                topic_id,
                artifact_ref,
            ),
            revision_id=revision_id,
            content_sha256=content_sha256,
            stale_reason=StaleReason.VALIDATION_OUTDATED,
        )

    def fact_check_status(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        *,
        revision_id: str | None,
        content_sha256: str | None,
    ) -> dict[str, Any]:
        return self._status(
            self.report_store.list_fact_checks(
                topic_id,
                artifact_ref,
            ),
            revision_id=revision_id,
            content_sha256=content_sha256,
            stale_reason=StaleReason.VALIDATION_OUTDATED,
        )

    def content_quality_status(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        *,
        revision_id: str | None,
        content_sha256: str | None,
    ) -> dict[str, Any]:
        status = self._status(
            self.report_store.list_content_quality(topic_id, artifact_ref),
            revision_id=revision_id,
            content_sha256=content_sha256,
            stale_reason=StaleReason.CONTENT_QUALITY_OUTDATED,
        )
        status["editorial_review"] = self.editorial_review_status(
            topic_id,
            revision_id=revision_id,
            content_sha256=content_sha256,
        )
        return status

    def save_editorial_review(
        self,
        topic_id: str,
        *,
        revision_id: str,
        content_sha256: str,
        operator_id: str,
        decision: str,
        notes: str,
        checklist: list[dict[str, Any]],
    ) -> EditorialReview:
        artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        revision = self._revision(topic_id, artifact_ref, revision_id)
        if revision.content_sha256 != content_sha256:
            raise ValidationError(
                "editorial review content_sha256 does not match the revision"
            )
        reports = [
            report
            for report in self.report_store.list_content_quality(
                topic_id,
                artifact_ref,
            )
            if report.revision_id == revision_id
            and report.content_sha256 == content_sha256
        ]
        if not reports:
            raise ValidationError(
                "a fresh content-quality report is required before editorial review"
            )
        rubric_data = reports[-1].editorial_rubric
        if not rubric_data:
            raise ValidationError(
                "the content-quality report does not contain an editorial rubric"
            )
        rubric = EditorialRubric.from_dict(rubric_data)
        if not isinstance(checklist, list) or not all(
            isinstance(item, dict) for item in checklist
        ):
            raise ValidationError("editorial checklist must be a list of objects")
        parsed = tuple(
            EditorialChecklistItem.from_dict(item) for item in checklist
        )
        if tuple(item.dimension_id for item in parsed) != tuple(
            item.dimension_id for item in rubric.dimensions
        ):
            raise ValidationError(
                "editorial checklist does not match the current rubric"
            )
        review = EditorialReview(
            review_id=_report_id("editorial"),
            topic_id=topic_id,
            revision_id=revision_id,
            content_sha256=content_sha256,
            operator_id=operator_id,
            decision=decision,
            notes=notes,
            created_at=_timestamp(),
            checklist=parsed,
            rubric_version=rubric.rubric_version,
        )
        self.editorial_review_store.save(review)
        return review

    def editorial_review_status(
        self,
        topic_id: str,
        *,
        revision_id: str | None,
        content_sha256: str | None,
    ) -> dict[str, Any]:
        reviews = self.editorial_review_store.list(topic_id)
        if not reviews:
            return {"available": False, "stale": False}
        current = [
            review
            for review in reviews
            if review.revision_id == revision_id
            and review.content_sha256 == content_sha256
        ]
        latest = current[-1] if current else reviews[-1]
        return {
            "available": True,
            "stale": not bool(current),
            "review": latest.to_dict(),
        }

    @staticmethod
    def _status(
        reports: list[Any],
        *,
        revision_id: str | None,
        content_sha256: str | None,
        stale_reason: StaleReason,
    ) -> dict[str, Any]:
        if not reports:
            return {"available": False, "stale": False}
        current_reports = [
            report
            for report in reports
            if report.revision_id == revision_id
            and report.content_sha256 == content_sha256
        ]
        stale = not current_reports
        latest = (
            current_reports[-1] if current_reports else reports[-1]
        )
        return {
            "available": True,
            "stale": stale,
            "stale_reason": (
                stale_reason.value
                if stale
                else None
            ),
            "report": latest.to_dict(),
        }

    def _revision(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ArtifactRevision:
        return self.revision_store.load_revision(
            topic_id,
            artifact_ref,
            revision_id,
        )


def _validate_revision_content(revision: ArtifactRevision) -> None:
    content = revision.content
    kind = revision.artifact_ref.kind
    try:
        if kind == ArtifactKind.OUTLINE:
            outline = OutlineDocument.from_dict(_mapping(content))
            validate_outline(outline, expected_topic=revision.topic_id)
            return
        if kind == ArtifactKind.SCENE_PLAN:
            scenes = ScenesDocument.from_dict(_mapping(content))
            validate_scenes(scenes, expected_topic=revision.topic_id)
            return
        if kind == ArtifactKind.SCENE:
            scene = ScenePlan.from_dict(_mapping(content))
            scene.order = 1
            validate_scenes(
                ScenesDocument(
                    topic=revision.topic_id,
                    scenes=[scene],
                ),
                expected_topic=revision.topic_id,
            )
            return
        if kind == ArtifactKind.SCENE_SCRIPT:
            script = SceneScript.from_dict(_mapping(content))
            validate_scene_scripts(
                SceneScriptsDocument(
                    topic=revision.topic_id,
                    scenes=[script],
                ),
                expected_topic=revision.topic_id,
            )
            return
        if kind == ArtifactKind.FINAL_SCRIPT:
            text = _content_text(content)
            validate_assembled_script(text)
            if len(text.strip()) < MIN_SCRIPT_CHARS:
                raise ValidationError(
                    f"final script is shorter than {MIN_SCRIPT_CHARS} chars"
                )
            return
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"invalid artifact content: {exc}") from exc
    raise ValidationError(f"unsupported artifact kind: {kind.value}")


def _content_metrics(content: Any) -> dict[str, Any]:
    text = _content_text(content)
    return {
        "char_count": len(text.strip()),
        "word_count": len(text.split()),
        "line_count": len(
            [line for line in text.splitlines() if line.strip()]
        ),
    }


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
    )


def _quality_text(revision: ArtifactRevision) -> str:
    if revision.artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
        if not isinstance(revision.content, str):
            raise ValidationError("final script quality input must be text")
        return revision.content
    if revision.artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
        if not isinstance(revision.content, dict):
            raise ValidationError("scene script quality input must be an object")
        narration = revision.content.get("narration")
        if not isinstance(narration, str):
            raise ValidationError("scene script narration must be text")
        title = str(revision.content.get("title") or "Scene")
        return f"Scene 1: {title}\n{narration}\n"
    raise ValidationError(
        "content quality supports final_script and scene_script artifacts"
    )


def _mapping(content: Any) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError("artifact content must be an object")
    return dict(content)


def _report_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:20]}"


def _timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )
