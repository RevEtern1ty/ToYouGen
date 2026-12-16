"""Export an exact script revision, current approval or explicit draft."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.application.provenance import ProvenanceService
from core.application.topic.validation import validate_topic_id
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    calculate_content_sha256,
)
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.script_integrity import is_sha256
from core.production.products.etsy.generate_markdown import build_markdown
from exceptions.validation import ValidationError


FINAL_SCRIPT_REF = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
EXPORT_FORMATS = frozenset({"txt", "md", "json"})
EXPORT_TARGETS = frozenset({"approved", "draft", "latest", "revision"})


@dataclass(frozen=True)
class ExportResult:
    topic: str
    artifact_ref: ArtifactRef
    target_kind: str
    target_id: str
    format: str
    path: str
    content_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "artifact_ref": self.artifact_ref.to_dict(),
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "format": self.format,
            "path": self.path,
            "content_sha256": self.content_sha256,
        }


class ExportService:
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
        self.provenance_service = ProvenanceService(ProvenanceStore(self.output_dir))

    def export_final_script(
        self,
        topic: str,
        *,
        export_format: str,
        target: str = "approved",
        revision_id: str | None = None,
    ) -> ExportResult:
        topic_id = validate_topic_id(topic)
        normalized_format = _normalize_choice(export_format, EXPORT_FORMATS, "format")
        content, target_kind, target_id = self.resolve_content(
            topic_id,
            target=target,
            revision_id=revision_id,
        )
        text = _content_to_script_text(content).strip()
        if not text:
            raise ValidationError("Cannot export empty final script")

        content_sha256 = calculate_content_sha256(content)
        filename = _export_filename(target_kind, target_id, normalized_format)
        export_path = self._exports_root(topic_id) / filename
        if normalized_format == "txt":
            atomic_write_text(export_path, text + "\n")
        elif normalized_format == "md":
            atomic_write_text(export_path, build_markdown(topic_id, text))
        else:
            atomic_write_json(
                export_path,
                {
                    "schema_version": 1,
                    "topic": topic_id,
                    "artifact_ref": FINAL_SCRIPT_REF.to_dict(),
                    "target_kind": target_kind,
                    "target_id": target_id,
                    "content_sha256": content_sha256,
                    "content": content,
                },
            )

        result = ExportResult(
            topic=topic_id,
            artifact_ref=FINAL_SCRIPT_REF,
            target_kind=target_kind,
            target_id=target_id,
            format=normalized_format,
            path=str(export_path),
            content_sha256=content_sha256,
        )
        self.provenance_service.record(
            topic=topic_id,
            artifact_ref=FINAL_SCRIPT_REF,
            event_type="artifact_exported",
            actor="user",
            to_id=target_id,
            metadata={
                "target_kind": target_kind,
                "format": normalized_format,
                "path": str(export_path),
                "content_sha256": content_sha256,
            },
        )
        return result

    def resolve_content(
        self,
        topic: str,
        *,
        target: str,
        revision_id: str | None,
    ) -> tuple[Any, str, str]:
        normalized_target = _normalize_choice(target, EXPORT_TARGETS, "target")
        if revision_id is not None and normalized_target != "revision":
            raise ValidationError("--revision requires --target revision")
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

        resolved = ArtifactResolutionService(
            self.output_dir, self.revision_store, self.approval_store
        ).resolve(topic, FINAL_SCRIPT_REF, require_approval=True, allow_legacy_fallback=False)
        return resolved.content, "revision", resolved.target_id

    def _exports_root(self, topic: str) -> Path:
        topic_root = ensure_within_root(self.output_dir / topic, self.output_dir)
        export_root = ensure_within_root(topic_root / "exports", topic_root)
        export_root.mkdir(parents=True, exist_ok=True)
        return export_root


def _normalize_choice(value: str, choices: frozenset[str], label: str) -> str:
    normalized = str(value or "").strip().lower()
    if normalized not in choices:
        raise ValidationError(f"{label} must be one of: {', '.join(sorted(choices))}")
    return normalized


def _content_to_script_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, sort_keys=True, indent=2)


def _export_filename(target_kind: str, target_id: str, export_format: str) -> str:
    if target_id != DRAFT_CURRENT_ID:
        artifact_paths.validate_storage_id(target_id, "export target id")
    suffix = target_id[:12] if is_sha256(target_id) else target_id
    return f"final_script_{target_kind}_{suffix}.{export_format}"
