from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.text_generation.io import read_json


FINAL_SCRIPT_REF = ArtifactRef(ArtifactKind.FINAL_SCRIPT)


class QualityReportService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        approval_store: ApprovalStore | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.draft_store = draft_store or DraftStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)

    def load_quality_report(
        self,
        topic: str,
        *,
        target: str | None = None,
        revision_id: str | None = None,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic)
        target_binding = self._resolve_target(topic_id, target, revision_id)
        return {
            "topic": topic_id,
            "target": target_binding,
            "validation": self._report_binding(
                topic_id,
                "script_validation.json",
                target_binding,
            ),
            "fact_check": self._report_binding(
                topic_id,
                "script_fact_report.json",
                target_binding,
            ),
        }

    def _resolve_target(
        self,
        topic: str,
        target: str | None,
        revision_id: str | None,
    ) -> dict[str, Any]:
        normalized_target = (target or "auto").strip().lower()
        if normalized_target == "revision":
            return self._revision_target(topic, revision_id)
        if normalized_target == "draft":
            return self._draft_target(topic)
        if normalized_target == "approved":
            return self._approved_target(topic)
        if normalized_target == "latest":
            return self._latest_revision_target(topic)
        if normalized_target == "script_file":
            return self._script_file_target(topic)

        approval_path = self.approval_store.approval_path(topic, FINAL_SCRIPT_REF)
        if approval_path.exists():
            return self._approved_target(topic)

        draft_path = self.draft_store.current_draft_path(topic, FINAL_SCRIPT_REF)
        if draft_path.exists():
            return self._draft_target(topic)

        latest = self._latest_revision_target(topic)
        if latest["target_kind"] != "missing":
            return latest
        return self._script_file_target(topic)

    def _draft_target(self, topic: str) -> dict[str, Any]:
        draft_path = self.draft_store.current_draft_path(topic, FINAL_SCRIPT_REF)
        if not draft_path.exists():
            return _missing_target("draft")
        draft = self.draft_store.load_current_draft(topic, FINAL_SCRIPT_REF)
        return _content_target(
            target_kind="draft",
            target_id=DRAFT_CURRENT_ID,
            content=draft.content,
            is_stale=draft.is_stale,
        )

    def _approved_target(self, topic: str) -> dict[str, Any]:
        approval_path = self.approval_store.approval_path(topic, FINAL_SCRIPT_REF)
        if not approval_path.exists():
            return _missing_target("approved")
        approval = self.approval_store.load_approval(topic, FINAL_SCRIPT_REF)
        if approval.approved_target_kind == ApprovalTargetKind.DRAFT:
            return self._draft_target(topic)
        return self._revision_target(topic, approval.approved_target_id)

    def _latest_revision_target(self, topic: str) -> dict[str, Any]:
        revisions = self.revision_store.list_revisions(topic, FINAL_SCRIPT_REF)
        if not revisions:
            return _missing_target("latest")
        revision = revisions[-1]
        return _content_target(
            target_kind="revision",
            target_id=revision.revision_id,
            content=revision.content,
            is_stale=False,
        )

    def _revision_target(
        self,
        topic: str,
        revision_id: str | None,
    ) -> dict[str, Any]:
        if not revision_id:
            return _missing_target("revision")
        revision = self.revision_store.load_revision(topic, FINAL_SCRIPT_REF, revision_id)
        return _content_target(
            target_kind="revision",
            target_id=revision.revision_id,
            content=revision.content,
            is_stale=False,
        )

    def _script_file_target(self, topic: str) -> dict[str, Any]:
        script_path = self.output_dir / topic / "script.txt"
        if not script_path.exists() or not script_path.is_file():
            return _missing_target("script_file")
        content = script_path.read_text(encoding="utf-8")
        return {
            **_content_target(
                target_kind="script_file",
                target_id="script.txt",
                content=content,
                is_stale=False,
            ),
            "script_file_sha256": calculate_script_sha256(script_path),
        }

    def _report_binding(
        self,
        topic: str,
        filename: str,
        target_binding: dict[str, Any],
    ) -> dict[str, Any]:
        report_path = self.output_dir / topic / filename
        report = read_json(report_path) if report_path.exists() else None
        report_script_sha256 = report.get("script_sha256") if report else None
        artifact_binding = report.get("artifact_binding", {}) if report else {}
        target_script_sha256 = target_binding.get("target_script_sha256")
        return {
            "exists": report is not None,
            "path": str(report_path),
            "report": report,
            "binding": {
                "artifact_ref": FINAL_SCRIPT_REF.to_dict(),
                "target_kind": target_binding.get("target_kind"),
                "target_id": target_binding.get("target_id"),
                "target_content_sha256": target_binding.get("target_content_sha256"),
                "target_script_sha256": target_script_sha256,
                "report_script_sha256": report_script_sha256,
                "report_revision_id": artifact_binding.get("revision_id"),
                "validator_version": artifact_binding.get("validator_version"),
                "is_current_for_target": bool(
                    report_script_sha256
                    and target_script_sha256
                    and report_script_sha256 == target_script_sha256
                    and (
                        not artifact_binding
                        or artifact_binding.get("target_id")
                        == target_binding.get("target_id")
                    )
                ),
            },
        }


def _content_target(
    *,
    target_kind: str,
    target_id: str,
    content: Any,
    is_stale: bool,
) -> dict[str, Any]:
    text = _content_to_script_text(content)
    return {
        "artifact_ref": FINAL_SCRIPT_REF.to_dict(),
        "target_kind": target_kind,
        "target_id": target_id,
        "target_content_sha256": calculate_content_sha256(content),
        "target_script_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "is_stale": is_stale,
    }


def _content_to_script_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, sort_keys=True, indent=2)


def _missing_target(target_kind: str) -> dict[str, Any]:
    return {
        "artifact_ref": FINAL_SCRIPT_REF.to_dict(),
        "target_kind": "missing",
        "requested_target_kind": target_kind,
        "target_id": None,
        "target_content_sha256": None,
        "target_script_sha256": None,
        "is_stale": False,
    }
