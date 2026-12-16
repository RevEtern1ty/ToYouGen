"""Convert a Text Factory project into a new managed runtime without editing the source."""

import json
import shutil
from pathlib import Path

from core.application.artifacts.migration_service import ArtifactMigrationService
from core.application.topic.validation import validate_topic_id, validate_topic_input
from core.domain.artifacts.approval import ApprovalPointer, ApprovalSource
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.revision import (
    ArtifactKind, ArtifactRef, ArtifactRevision, calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.atomic import atomic_publish_directory
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import ensure_within_root, is_link_like
from core.infrastructure.storage.revision_store import RevisionStore
from core.infrastructure.storage.topic_registry import load_registry, save_registry
from exceptions.validation import ValidationError


def _check_tree(root: Path, folder: Path) -> None:
    ensure_within_root(folder, root)
    if not folder.is_dir() or is_link_like(folder):
        raise ValidationError(f"Expected a local project directory: {folder}")
    for path in folder.rglob("*"):
        if is_link_like(path) or not (path.is_dir() or path.is_file()):
            raise ValidationError(f"Unsupported project entry: {path}")


def _record(path: Path, artifacts: Path) -> tuple[dict, ArtifactRef]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["schema_version"] != 1:
        raise ValidationError("Unsupported Text Factory schema")
    old_ref = data.pop("artifact_ref")
    old_kind = old_ref["kind"]
    directory = {
        "outline": "outline", "scenes": "scenes",
        "scene_script": "scene_scripts", "final_script": "final_script",
    }[old_kind]
    kind = ArtifactKind.SCENE_PLAN if old_kind == "scenes" else ArtifactKind(old_kind)
    ref = ArtifactRef(kind, old_ref.get("item_id"))
    root = artifacts / directory
    if ref.item_id:
        root /= ref.item_id
    if path.name == "artifact.json":
        expected = root / "revisions" / data["revision_id"] / "artifact.json"
    elif path.name == "approved.json":
        expected = root / "approved.json"
    else:
        expected = root / "drafts" / "current.json"
    if expected != path:
        raise ValidationError(f"Artifact does not match its storage path: {path}")
    return data, ref


def _convert(artifacts: Path, topic: str, output: Path) -> dict[str, int]:
    store = RevisionStore(output)
    approvals = ApprovalStore(output)
    drafts = DraftStore(output)
    counts = {"revisions": 0, "approvals": 0, "drafts": 0}
    if any(artifacts.rglob("revision.json")):
        raise ValidationError("The source already contains managed revisions")
    for path in sorted(artifacts.rglob("artifact.json")):
        data, ref = _record(path, artifacts)
        revision = ArtifactRevision.from_dict({
            **data, "topic_id": topic, "artifact_kind": ref.kind.value, "artifact_id": ref.artifact_id,
        })
        store.save_revision(topic, revision)
        counts["revisions"] += 1
    if not counts["revisions"]:
        raise ValidationError("No versioned Text Factory revisions were found")
    for path in sorted(artifacts.rglob("drafts/current.json")):
        data, ref = _record(path, artifacts)
        base = store.load_revision(topic, ref, data["base_revision_id"])
        if base.content_sha256 != data["base_sha256"]:
            raise ValidationError("Draft base hash mismatch")
        draft = ArtifactDraft(
            topic_id=topic, artifact_ref=ref, draft_id=data["draft_id"],
            base_revision_id=base.revision_id, base_content_sha256=base.content_sha256,
            content=data["content"], current_content_sha256=calculate_content_sha256(data["content"]),
            updated_at=data["updated_at"], metadata={
                "is_stale": data["is_stale"], "editor_state": data["editor_state"],
                "updated_by": data["updated_by"],
            },
        )
        drafts.compare_and_swap_current_draft(topic, draft, expected_content_sha256=None)
        counts["drafts"] += 1
    for path in sorted(artifacts.rglob("approved.json")):
        data, ref = _record(path, artifacts)
        if data["approved_target_kind"] != "revision":
            raise ValidationError("Snapshot any mutable approval in the original application first")
        approved = store.load_revision(topic, ref, data["approved_target_id"])
        pointer = ApprovalPointer(
            topic_id=topic, artifact_ref=ref, approved_revision_id=approved.revision_id,
            approved_content_sha256=approved.content_sha256, approved_at=data["approved_at"],
            approval_source=ApprovalSource.MIGRATION, metadata={
                **data.get("metadata", {}), "approved_by": data["approved_by"],
                "comment": data.get("comment"),
            },
        )
        approvals.save_approval(topic, pointer)
        if ref.kind == ArtifactKind.SCENE_PLAN:
            ArtifactMigrationService(output).import_scene_plan(
                topic, approved.content, approve=not pointer.metadata.get("is_stale", False)
            )
        counts["approvals"] += 1
    return counts


def import_text_factory(source: Path, destination: Path, topic: str) -> dict:
    """Stage one registered project and publish it only after every record validates."""
    topic = validate_topic_id(topic)
    root = source.resolve(strict=True)
    if destination.exists() or is_link_like(destination):
        raise ValidationError("Choose a new, unused destination outside the old project")
    destination = destination.resolve()
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValidationError("The source and destination must be separate")
    project = root / "data" / topic
    assets = root / "output" / topic / "text_factory" / "artifacts"
    _check_tree(root, project)
    _check_tree(root, assets)
    registry = ensure_within_root(root / "topics.yaml", root)
    if is_link_like(registry):
        raise ValidationError("The source registry must be a regular file")
    entries = load_registry(registry)
    if topic not in entries:
        raise ValidationError(f"Project is missing from topics.yaml: {topic}")
    validate_topic_input(topic, project)
    result = {"topic": topic, "runtime": str(destination)}

    def build(staging: Path) -> None:
        shutil.copytree(project, staging / "projects" / topic)
        save_registry({topic: entries[topic]}, staging / "projects" / "topics.yaml")
        try:
            result.update(_convert(assets, topic, staging / "outputs"))
        except (KeyError, TypeError, ValueError) as error:
            raise ValidationError(f"Invalid legacy artifact: {error}") from error

    atomic_publish_directory(destination, build, replace_existing=False)
    return result
