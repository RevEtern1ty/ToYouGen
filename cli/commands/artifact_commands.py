from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.compare_service import ArtifactCompareService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.restore_service import ArtifactRestoreService
from core.application.artifacts.materialization_service import (
    ArtifactMaterializationService,
)
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def handle_artifact(args) -> int:
    revision_store = RevisionStore(OUTPUT_DIR)
    draft_store = DraftStore(OUTPUT_DIR)
    approval_store = ApprovalStore(OUTPUT_DIR)
    if args.artifact_cmd == "tree":
        _print_json(
            {
                "outline": ["scenes"],
                "scenes": ["scene_script"],
                "scene_script": ["final_script"],
                "final_script": ["quality", "export"],
            }
        )
        return 0

    if args.artifact_cmd == "stale":
        approvals = []
        for path in sorted((OUTPUT_DIR / args.topic / "text_factory" / "approvals").rglob("current.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("metadata", {}).get("is_stale"):
                approvals.append(payload)
        _print_json({"topic": args.topic, "count": len(approvals), "approvals": approvals})
        return 0

    artifact_ref = _artifact_ref(args)

    if args.artifact_cmd == "history":
        revisions = revision_store.list_revisions(args.topic, artifact_ref)
        _print_json({"revisions": [revision.to_dict() for revision in revisions]})
        return 0

    if args.artifact_cmd == "current":
        resolved = ArtifactResolutionService(OUTPUT_DIR).resolve(
            args.topic,
            artifact_ref,
            require_approval=True,
        )
        _print_json(resolved.to_dict())
        return 0

    if args.artifact_cmd == "diff":
        result = ArtifactCompareService(revision_store).compare_revisions(
            args.topic,
            artifact_ref,
            args.left,
            args.right,
        )
        _print_json(result.to_dict())
        return 0

    if args.artifact_cmd == "draft":
        if args.draft_cmd == "get":
            draft = draft_store.load_current_draft(args.topic, artifact_ref)
            _print_json(draft.to_dict())
            return 0
        if args.draft_cmd == "save":
            payload = _read_artifact_payload(args.kind, args.file)
            base_revision_id = args.base_revision or payload.get("base_revision_id")
            base_sha256 = args.base_sha or payload.get("base_sha256")
            if not base_revision_id or not base_sha256:
                raise ValidationError(
                    "artifact draft save requires base_revision_id and base_sha256"
                )
            content = payload["content"] if "content" in payload else payload
            editor_state = payload.get("editor_state") if isinstance(payload, dict) else None
            draft = ArtifactDraftService(draft_store, revision_store).save_current_draft(
                args.topic,
                artifact_ref,
                base_revision_id=str(base_revision_id),
                base_sha256=str(base_sha256),
                content=content,
                editor_state=_optional_mapping(editor_state),
            )
            _print_json(draft.to_dict())
            return 0

    if args.artifact_cmd == "approve":
        service = ApprovalService(approval_store, revision_store, draft_store)
        target_kind = ApprovalTargetKind(args.target)
        if target_kind == ApprovalTargetKind.REVISION:
            if not args.id:
                raise ValidationError("artifact approve --target revision requires --id")
            approval = service.approve_revision(
                args.topic,
                artifact_ref,
                args.id,
                comment=args.comment,
            )
        else:
            if args.id and args.id != DRAFT_CURRENT_ID:
                raise ValidationError(f"draft target id must be {DRAFT_CURRENT_ID}")
            approval = service.approve_current_draft(
                args.topic,
                artifact_ref,
                comment=args.comment,
            )
        _print_json(approval.to_dict())
        return 0

    if args.artifact_cmd == "restore":
        revision, approval = ArtifactRestoreService(
            revision_store,
            approval_store,
            draft_store,
        ).restore_revision(
            args.topic,
            artifact_ref,
            args.revision,
            approve=not args.no_approve,
            comment=args.comment,
        )
        _print_json(
            {
                "revision": revision.to_dict(),
                "approval": approval.to_dict() if approval else None,
            }
        )
        return 0

    if args.artifact_cmd == "materialize":
        result = ArtifactMaterializationService(OUTPUT_DIR).materialize(
            args.topic,
            artifact_ref,
        )
        _print_json(result.to_dict())
        return 0

    return 2


def _artifact_ref(args) -> ArtifactRef:
    return ArtifactRef(ArtifactKind(args.kind), item_id=getattr(args, "item_id", None))


def _read_artifact_payload(kind: str, path_value: str) -> Any:
    path = Path(path_value)
    if ArtifactKind(kind) == ArtifactKind.FINAL_SCRIPT and path.suffix.lower() != ".json":
        return {"content": path.read_text(encoding="utf-8")}

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValidationError(f"Artifact JSON file must contain an object: {path}")
    return data


def _optional_mapping(value: object) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError("editor_state must be an object")
    return value


def _print_json(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))
