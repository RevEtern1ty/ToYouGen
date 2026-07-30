from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.application.provenance import ProvenanceService
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.atomic import (
    atomic_write_bytes,
    atomic_write_json,
)
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content import validate_script
from core.production.content.script_fact_check import fact_check_script
from core.service.quality_report_service import QualityReportService
from exceptions.validation import ValidationError


FINAL_SCRIPT_REF = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
QUALITY_TARGETS = frozenset({"approved", "draft", "latest", "revision"})


@dataclass(frozen=True)
class QualityActionResult:
    topic: str
    action: str
    artifact_ref: ArtifactRef
    target_kind: str
    target_id: str
    target_content_sha256: str
    target_script_sha256: str
    script_path: str
    report: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "action": self.action,
            "artifact_ref": self.artifact_ref.to_dict(),
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "target_content_sha256": self.target_content_sha256,
            "target_script_sha256": self.target_script_sha256,
            "script_path": self.script_path,
            "report": self.report,
        }


class QualityActionService:
    def __init__(
        self,
        output_dir: Path | None = None,
        data_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        approval_store: ApprovalStore | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.draft_store = draft_store or DraftStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)
        self.provenance_service = ProvenanceService(ProvenanceStore(self.output_dir))

    def validate_final_script(
        self,
        topic: str,
        *,
        target: str = "approved",
        revision_id: str | None = None,
    ) -> QualityActionResult:
        topic_id, resolved = self._prepare_target_script(
            topic,
            target=target,
            revision_id=revision_id,
        )
        validate_script.run(
            topic_id,
            {"script_path": str(resolved.script_path)},
            context={"output_dir": str(self.output_dir)},
        )
        self._bind_report(
            topic_id,
            "script_validation.json",
            resolved,
            validator_version="script-validator-v1",
        )
        return self._result(topic_id, "validate", resolved)

    def fact_check_final_script(
        self,
        topic: str,
        *,
        target: str = "approved",
        revision_id: str | None = None,
    ) -> QualityActionResult:
        topic_id, resolved = self._prepare_target_script(
            topic,
            target=target,
            revision_id=revision_id,
        )
        artifacts = {
            "script_path": str(resolved.script_path),
            "facts_path": str(self.output_dir / topic_id / "facts.yaml"),
        }
        validate_script.run(
            topic_id,
            artifacts,
            context={"output_dir": str(self.output_dir)},
        )
        fact_check_script.run(
            topic_id,
            artifacts,
            context={
                "output_dir": str(self.output_dir),
                "data_dir": str(self.data_dir),
            },
        )
        self._bind_report(
            topic_id,
            "script_validation.json",
            resolved,
            validator_version="script-validator-v1",
        )
        self._bind_report(
            topic_id,
            "script_fact_report.json",
            resolved,
            validator_version="local-fact-check-v1",
        )
        return self._result(topic_id, "fact_check", resolved)

    def _prepare_target_script(
        self,
        topic: str,
        *,
        target: str,
        revision_id: str | None,
    ) -> tuple[str, "_ResolvedTarget"]:
        topic_id = validate_topic_id(topic)
        content, target_kind, target_id = self._resolve_content(
            topic_id,
            target=target,
            revision_id=revision_id,
        )
        text = _content_to_script_text(content)
        if not text.strip():
            raise ValidationError("Cannot validate empty final script")

        topic_root = ensure_within_root(self.output_dir / topic_id, self.output_dir)
        quality_root = ensure_within_root(
            topic_root / "text_factory" / "quality_inputs",
            topic_root,
        )
        script_path = ensure_within_root(
            quality_root / f"{_sha256_text(text)[:24]}.txt",
            quality_root,
        )
        atomic_write_bytes(script_path, text.encode("utf-8"))

        content_sha256 = calculate_content_sha256(content)
        script_sha256 = _sha256_text(text)
        self.provenance_service.record(
            topic=topic_id,
            artifact_ref=FINAL_SCRIPT_REF,
            event_type="artifact_quality_target_prepared",
            actor="user",
            to_id=target_id,
            metadata={
                "target_kind": target_kind,
                "script_path": str(script_path),
                "content_sha256": content_sha256,
                "script_sha256": script_sha256,
            },
        )
        return topic_id, _ResolvedTarget(
            target_kind=target_kind,
            target_id=target_id,
            target_content_sha256=content_sha256,
            target_script_sha256=script_sha256,
            script_path=script_path,
        )

    def _bind_report(
        self,
        topic: str,
        filename: str,
        resolved: "_ResolvedTarget",
        *,
        validator_version: str,
    ) -> None:
        path = self.output_dir / topic / filename
        if not path.is_file():
            raise ValidationError(f"Quality report was not created: {path}")
        report = json.loads(path.read_text(encoding="utf-8"))
        report["artifact_binding"] = {
            "artifact_kind": ArtifactKind.FINAL_SCRIPT.value,
            "artifact_id": ArtifactKind.FINAL_SCRIPT.value,
            "revision_id": (
                resolved.target_id
                if resolved.target_kind == "revision"
                else None
            ),
            "target_kind": resolved.target_kind,
            "target_id": resolved.target_id,
            "content_sha256": resolved.target_content_sha256,
            "script_sha256": resolved.target_script_sha256,
            "validator_version": validator_version,
            "created_at": _utc_timestamp(),
        }
        atomic_write_json(path, report)

    def _resolve_content(
        self,
        topic: str,
        *,
        target: str,
        revision_id: str | None,
    ) -> tuple[Any, str, str]:
        normalized_target = _normalize_choice(target, QUALITY_TARGETS, "target")
        if normalized_target == "draft":
            draft = self.draft_store.load_current_draft(topic, FINAL_SCRIPT_REF)
            return draft.content, "draft", DRAFT_CURRENT_ID
        if normalized_target == "revision":
            if not revision_id:
                raise ValidationError("revision target requires revision_id")
            revision = self.revision_store.load_revision(
                topic,
                FINAL_SCRIPT_REF,
                revision_id,
            )
            return revision.content, "revision", revision.revision_id
        if normalized_target == "latest":
            revisions = self.revision_store.list_revisions(topic, FINAL_SCRIPT_REF)
            if not revisions:
                raise ValidationError("No final script revisions are available")
            revision = revisions[-1]
            return revision.content, "revision", revision.revision_id

        approval = self.approval_store.load_approval(topic, FINAL_SCRIPT_REF)
        if approval.approved_target_kind == ApprovalTargetKind.DRAFT:
            draft = self.draft_store.load_current_draft(topic, FINAL_SCRIPT_REF)
            return draft.content, "draft", DRAFT_CURRENT_ID
        revision = self.revision_store.load_revision(
            topic,
            FINAL_SCRIPT_REF,
            approval.approved_target_id,
        )
        return revision.content, "revision", revision.revision_id

    def _result(
        self,
        topic: str,
        action: str,
        resolved: "_ResolvedTarget",
    ) -> QualityActionResult:
        report = QualityReportService(
            self.output_dir,
            revision_store=self.revision_store,
            draft_store=self.draft_store,
            approval_store=self.approval_store,
        ).load_quality_report(
            topic,
            target=resolved.target_kind,
            revision_id=(
                resolved.target_id if resolved.target_kind == "revision" else None
            ),
        )
        self.provenance_service.record(
            topic=topic,
            artifact_ref=FINAL_SCRIPT_REF,
            event_type=f"artifact_{action}_completed",
            actor="user",
            to_id=resolved.target_id,
            metadata={
                "target_kind": resolved.target_kind,
                "script_path": str(resolved.script_path),
                "target_content_sha256": resolved.target_content_sha256,
                "target_script_sha256": resolved.target_script_sha256,
            },
        )
        return QualityActionResult(
            topic=topic,
            action=action,
            artifact_ref=FINAL_SCRIPT_REF,
            target_kind=resolved.target_kind,
            target_id=resolved.target_id,
            target_content_sha256=resolved.target_content_sha256,
            target_script_sha256=resolved.target_script_sha256,
            script_path=str(resolved.script_path),
            report=report,
        )


@dataclass(frozen=True)
class _ResolvedTarget:
    target_kind: str
    target_id: str
    target_content_sha256: str
    target_script_sha256: str
    script_path: Path


def _normalize_choice(value: str, choices: frozenset[str], label: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized not in choices:
        raise ValidationError(f"{label} must be one of: {', '.join(sorted(choices))}")
    return normalized


def _content_to_script_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, sort_keys=True, indent=2)


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _utc_timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
