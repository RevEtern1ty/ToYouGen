"""Inspect immutable revisions, approve exact targets and publish compatibility files."""

import json
from dataclasses import asdict

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.compatibility_service import ArtifactCompatibilityService
from core.application.artifacts.dependency_service import ArtifactDependencyService
from core.application.artifacts.history_service import ArtifactHistoryService
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def handle_artifact(args) -> int:
    print(json.dumps(_artifact_action(args), indent=2))
    return 0


def _artifact_action(args) -> dict:
    action = args.artifact_cmd
    deps = ArtifactDependencyService()
    if action == "tree":
        final = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        return {
            "outline": ["scene_plan"],
            "scene_plan": ["scene"],
            "scene": ["scene_script"],
            "scene_script": ["final_script"],
            "final_script": [item.value for item in deps.downstream_logical_targets(final)],
        }
    topic = args.topic
    if action == "stale":
        outline = ArtifactRef(ArtifactKind.OUTLINE)
        stale = []
        for ref in [outline, *deps.downstream_refs(topic, outline)]:
            state = deps.current_stale_state(topic, ref)
            if state.stale:
                stale.append({"ref": ref.to_dict(), "state": state.to_dict()})
        return {"topic": topic, "count": len(stale), "artifacts": stale}

    kind = ArtifactKind.SCENE_PLAN if args.kind == "scenes" else ArtifactKind(args.kind)
    ref = ArtifactRef(kind, args.item_id)
    if action == "history":
        revisions = RevisionStore().list_revisions(topic, ref)
        return {"revisions": [r.to_dict() for r in revisions]}
    if action == "diff":
        return ArtifactHistoryService().compare_revisions(topic, ref, args.left, args.right).to_dict()
    if action == "approve":
        service = ApprovalService()
        if args.target == "draft":
            if args.id is not None:
                raise ValidationError("A draft approval does not take a revision ID")
            return service.approve_draft(topic, ref, comment=args.comment).to_dict()
        if not args.id:
            raise ValidationError("Revision approval requires --id")
        return service.approve_revision(topic, ref, args.id, comment=args.comment).to_dict()
    if action == "restore":
        draft = ArtifactHistoryService().restore_revision_as_draft(
            topic, ref, args.revision, expected_current_content_sha256=args.expected_draft_sha
        )
        approval = None
        if not args.no_approve:
            approval = ApprovalService().approve_draft(
                topic, ref, expected_current_content_sha256=draft.current_content_sha256,
                comment=args.comment,
            ).to_dict()
        return {"draft": draft.to_dict(), "approval": approval}

    resolved = ArtifactResolutionService().resolve(
        topic, ref, require_approval=True, allow_legacy_fallback=False
    )
    if action == "current":
        return asdict(resolved)
    compatibility = ArtifactCompatibilityService()
    if kind == ArtifactKind.SCENE_SCRIPT:
        path = compatibility.materialize_scene_scripts(topic)
    else:
        path = compatibility.materialize_active(topic, ref)
    if path is None:
        raise ValidationError("This artifact has no standalone compatibility file")
    return {"path": str(path), "revision_id": resolved.target_id}
