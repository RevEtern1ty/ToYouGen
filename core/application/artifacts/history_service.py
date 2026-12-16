"""List, compare and restore revisions while protecting referenced history."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence
from uuid import uuid4

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
    ArtifactStatus,
)
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import ensure_within_root, is_link_like
from core.infrastructure.storage.path_policy import native_path
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ArtifactRevisionSummary:
    revision_id: str
    parent_revision_id: str | None
    content_sha256: str
    source: str
    status: str
    created_at: str

    @classmethod
    def from_revision(cls, revision: ArtifactRevision) -> "ArtifactRevisionSummary":
        return cls(
            revision_id=revision.revision_id,
            parent_revision_id=revision.parent_revision_id,
            content_sha256=revision.content_sha256,
            source=revision.source.value,
            status=revision.status.value,
            created_at=revision.created_at,
        )

    def to_dict(self) -> dict[str, str | None]:
        return {
            "revision_id": self.revision_id,
            "parent_revision_id": self.parent_revision_id,
            "content_sha256": self.content_sha256,
            "source": self.source,
            "status": self.status,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class ArtifactRevisionCompareResult:
    artifact_ref: ArtifactRef
    left: ArtifactRevisionSummary
    right: ArtifactRevisionSummary
    changed: bool
    diff_format: str
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "changed": self.changed,
            "diff_format": self.diff_format,
            "diff": self.diff,
        }


class RevisionDeletionState(str, Enum):
    SAFE_TO_DELETE = "SAFE_TO_DELETE"
    IN_USE = "IN_USE"
    PROTECTED = "PROTECTED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class RevisionDependency:
    kind: str
    label: str
    path: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "kind": self.kind,
            "label": self.label,
            "path": self.path,
        }


@dataclass(frozen=True)
class RevisionSafetyAnalysis:
    revision_id: str
    state: RevisionDeletionState
    dependencies: tuple[RevisionDependency, ...]
    estimated_bytes: int
    hidden: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "state": self.state.value,
            "dependencies": [item.to_dict() for item in self.dependencies],
            "estimated_bytes": self.estimated_bytes,
            "hidden": self.hidden,
        }


class ArtifactHistoryService:
    def __init__(
        self,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        draft_service: ArtifactDraftService | None = None,
        *,
        reference_roots: Sequence[Path] = (),
    ) -> None:
        self.revision_store = revision_store or RevisionStore()
        self.draft_store = draft_store or DraftStore(self.revision_store.output_dir)
        self.approval_store = ApprovalStore(self.revision_store.output_dir)
        self.draft_service = draft_service or ArtifactDraftService(
            self.draft_store,
            self.revision_store,
        )
        self.reference_roots = tuple(Path(path) for path in reference_roots)

    def list_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRevisionSummary]:
        return [
            ArtifactRevisionSummary.from_revision(revision)
            for revision in self.revision_store.list_revisions(topic, artifact_ref)
        ]

    def compare_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        left_revision_id: str,
        right_revision_id: str,
    ) -> ArtifactRevisionCompareResult:
        if not left_revision_id or not right_revision_id:
            raise ValidationError("compare requires left and right revision ids")
        left = self.revision_store.load_revision(
            topic,
            artifact_ref,
            left_revision_id,
        )
        right = self.revision_store.load_revision(
            topic,
            artifact_ref,
            right_revision_id,
        )
        diff = difflib.unified_diff(
            _content_lines(left.content),
            _content_lines(right.content),
            fromfile=left.revision_id,
            tofile=right.revision_id,
            lineterm="",
        )
        return ArtifactRevisionCompareResult(
            artifact_ref=artifact_ref,
            left=ArtifactRevisionSummary.from_revision(left),
            right=ArtifactRevisionSummary.from_revision(right),
            changed=left.content_sha256 != right.content_sha256,
            diff_format="unified",
            diff="\n".join(diff),
        )

    def restore_revision_as_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None = None,
        restored_by: str = "user",
    ) -> ArtifactDraft:
        return self.draft_service.restore_revision_as_draft(
            topic,
            artifact_ref,
            revision_id,
            expected_current_content_sha256=expected_current_content_sha256,
            restored_by=restored_by,
        )

    def analyze_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[RevisionSafetyAnalysis]:
        topic_id = validate_topic_id(topic)
        revisions = self.revision_store.list_revisions(topic_id, artifact_ref)
        if not revisions:
            return []
        revision_ids = {item.revision_id for item in revisions}
        hidden = self._load_hidden(topic_id, artifact_ref)
        dependencies = {revision_id: [] for revision_id in revision_ids}
        errors = self._scan_references(
            topic_id,
            artifact_ref,
            revision_ids,
            dependencies,
        )

        latest_id = revisions[-1].revision_id
        dependencies[latest_id].append(
            RevisionDependency("current", "Current artifact revision")
        )
        approval_path = self.approval_store.approval_path(topic_id, artifact_ref)
        if approval_path.is_file():
            approval = self.approval_store.load_approval(topic_id, artifact_ref)
            if approval.approved_revision_id in dependencies:
                dependencies[approval.approved_revision_id].append(
                    RevisionDependency("approved", "Approved artifact revision")
                )
        draft_path = self.draft_store.current_draft_path(topic_id, artifact_ref)
        if draft_path.is_file():
            draft = self.draft_store.load_current_draft(topic_id, artifact_ref)
            if draft.base_revision_id in dependencies:
                dependencies[draft.base_revision_id].append(
                    RevisionDependency("current", "Base of the current draft")
                )

        analyses: list[RevisionSafetyAnalysis] = []
        for revision in revisions:
            items = list(dependencies[revision.revision_id])
            if revision.status == ArtifactStatus.APPROVED:
                items.append(
                    RevisionDependency("approved", "Historically approved revision")
                )
            items = _deduplicate_dependencies(items)
            protected = any(
                item.kind in {"current", "approved", "audit_trail"}
                for item in items
            )
            state = (
                RevisionDeletionState.PROTECTED
                if protected
                else RevisionDeletionState.UNKNOWN
                if errors
                else RevisionDeletionState.IN_USE
                if items
                else RevisionDeletionState.SAFE_TO_DELETE
            )
            analyses.append(
                RevisionSafetyAnalysis(
                    revision_id=revision.revision_id,
                    state=state,
                    dependencies=tuple(items),
                    estimated_bytes=_directory_size(
                        self.revision_store.revision_path(
                            topic_id,
                            artifact_ref,
                            revision.revision_id,
                        ).parent
                    ),
                    hidden=revision.revision_id in hidden,
                )
            )
        return analyses

    def analyze_project(self, topic: str) -> list[dict[str, Any]]:
        topic_id = validate_topic_id(topic)
        analyses: list[dict[str, Any]] = []
        for artifact_ref in self._artifact_refs(topic_id):
            for analysis in self.analyze_revisions(topic_id, artifact_ref):
                analyses.append(
                    {
                        "artifact_ref": artifact_ref.to_dict(),
                        **analysis.to_dict(),
                    }
                )
        return analyses

    def cleanup_preview(self, topic: str) -> dict[str, Any]:
        analyses = self.analyze_project(topic)
        safe = [
            item
            for item in analyses
            if item["state"] == RevisionDeletionState.SAFE_TO_DELETE.value
        ]
        protected = [item for item in analyses if item not in safe]
        return {
            "found_count": len(analyses),
            "protected_count": len(protected),
            "unused_count": len(safe),
            "estimated_reclaimed_bytes": sum(
                int(item["estimated_bytes"]) for item in safe
            ),
            "candidates": safe,
            "fingerprint": _analysis_fingerprint(analyses),
        }

    def delete_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        confirmation: str,
        actor: str = "workspace",
    ) -> dict[str, Any]:
        artifact_paths.validate_storage_id(revision_id, "revision_id")
        if confirmation != revision_id:
            raise ValidationError("revision deletion confirmation does not match")
        analyses = {
            item.revision_id: item
            for item in self.analyze_revisions(topic, artifact_ref)
        }
        analysis = analyses.get(revision_id)
        if analysis is None:
            raise ValidationError("revision does not exist")
        if analysis.state != RevisionDeletionState.SAFE_TO_DELETE:
            raise ArtifactConflictError(
                f"revision deletion is blocked: {analysis.state.value}"
            )
        deleted = self._delete_batch(
            validate_topic_id(topic),
            [(artifact_ref, analysis)],
            actor=actor,
        )
        return {"deleted": deleted, "audit_logged": True}

    def clean_unused_history(
        self,
        topic: str,
        *,
        expected_fingerprint: str,
        confirmation: str,
        actor: str = "workspace",
    ) -> dict[str, Any]:
        if confirmation != "DELETE_UNUSED_REVISIONS":
            raise ValidationError("history cleanup confirmation is required")
        preview = self.cleanup_preview(topic)
        if preview["fingerprint"] != expected_fingerprint:
            raise ArtifactConflictError(
                "revision dependencies changed; request a new cleanup preview"
            )
        targets = [
            (
                ArtifactRef.from_dict(item["artifact_ref"]),
                RevisionSafetyAnalysis(
                    revision_id=item["revision_id"],
                    state=RevisionDeletionState(item["state"]),
                    dependencies=tuple(
                        RevisionDependency(**dependency)
                        for dependency in item["dependencies"]
                    ),
                    estimated_bytes=int(item["estimated_bytes"]),
                    hidden=bool(item["hidden"]),
                ),
            )
            for item in preview["candidates"]
        ]
        deleted = self._delete_batch(
            validate_topic_id(topic),
            targets,
            actor=actor,
        )
        return {
            "deleted": deleted,
            "deleted_count": len(deleted),
            "reclaimed_bytes": preview["estimated_reclaimed_bytes"],
            "audit_logged": True,
        }

    def set_hidden(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        hidden: bool,
    ) -> dict[str, Any]:
        self.revision_store.load_revision(topic, artifact_ref, revision_id)
        values = self._load_hidden(topic, artifact_ref)
        if hidden:
            values.add(revision_id)
        else:
            values.discard(revision_id)
        path = self._visibility_path(topic, artifact_ref)
        atomic_write_json(
            path,
            {"schema_version": 1, "hidden_revision_ids": sorted(values)},
        )
        return {"revision_id": revision_id, "hidden": hidden}

    def _scan_references(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_ids: set[str],
        dependencies: dict[str, list[RevisionDependency]],
    ) -> list[str]:
        own_paths = {
            revision_id: self.revision_store.revision_path(
                topic,
                artifact_ref,
                revision_id,
            ).resolve(strict=False)
            for revision_id in revision_ids
        }
        errors: list[str] = []
        for root, scope in self._reference_scan_roots(topic):
            if not root.exists():
                continue
            for path in sorted(root.rglob("*.json")):
                if self._ignored_reference_path(path):
                    continue
                try:
                    document = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    errors.append(_relative_reference_path(path, root, scope))
                    continue
                for key_path, value in _string_values(document):
                    if value not in revision_ids:
                        continue
                    if path.resolve(strict=False) == own_paths[value]:
                        continue
                    kind = _dependency_kind(path, key_path)
                    dependencies[value].append(
                        RevisionDependency(
                            kind=kind,
                            label=_dependency_label(kind, path, key_path),
                            path=_relative_reference_path(path, root, scope),
                        )
                    )
        return errors

    def _reference_scan_roots(self, topic: str) -> Iterator[tuple[Path, str]]:
        topic_root = ensure_within_root(
            self.revision_store.output_dir / topic,
            self.revision_store.output_dir,
        )
        yield topic_root, "project"
        for index, base in enumerate(self.reference_roots, start=1):
            topic_candidate = base / topic
            if topic_candidate.exists():
                yield topic_candidate, f"external_{index}"
            elif base.name == ".jobs" and base.exists():
                yield base, "jobs"

    @staticmethod
    def _ignored_reference_path(path: Path) -> bool:
        return (
            path.name == "history_visibility.json"
            or "history_cleanup" in path.parts
        )

    def _artifact_refs(self, topic: str) -> Iterable[ArtifactRef]:
        for kind in ArtifactKind:
            root = artifact_paths.artifact_collection_root(
                self.revision_store.output_dir,
                topic,
                kind,
            )
            if kind in {ArtifactKind.SCENE, ArtifactKind.SCENE_SCRIPT}:
                if not root.is_dir():
                    continue
                for child in sorted(root.iterdir()):
                    if child.is_dir() and not child.name.startswith("."):
                        artifact_ref = ArtifactRef(kind, child.name)
                        if self.revision_store.has_revisions(topic, artifact_ref):
                            yield artifact_ref
                continue
            artifact_ref = ArtifactRef(kind)
            if self.revision_store.has_revisions(topic, artifact_ref):
                yield artifact_ref

    def _visibility_path(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return artifact_paths.artifact_child_path(
            self.revision_store.output_dir,
            topic,
            artifact_ref,
            "history_visibility.json",
        )

    def _load_hidden(self, topic: str, artifact_ref: ArtifactRef) -> set[str]:
        path = self._visibility_path(topic, artifact_ref)
        if not path.is_file():
            return set()
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("history visibility metadata is unreadable") from exc
        values = document.get("hidden_revision_ids", [])
        if not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            raise ValidationError("history visibility metadata is invalid")
        return set(values)

    def _delete_batch(
        self,
        topic: str,
        targets: Sequence[tuple[ArtifactRef, RevisionSafetyAnalysis]],
        *,
        actor: str,
    ) -> list[dict[str, Any]]:
        if not targets:
            return []
        audit_root = ensure_within_root(
            self.revision_store.output_dir
            / topic
            / artifact_paths.TEXT_FACTORY_DIR_NAME
            / "history_cleanup",
            self.revision_store.output_dir,
        )
        audit_root.mkdir(parents=True, exist_ok=True)
        operation_id = f"cleanup_{uuid4().hex}"
        journal_path = audit_root / f"{operation_id}.json"
        records = [
            {
                "artifact_ref": artifact_ref.to_dict(),
                "revision_id": analysis.revision_id,
                "estimated_bytes": analysis.estimated_bytes,
            }
            for artifact_ref, analysis in targets
        ]
        journal = {
            "schema_version": 1,
            "operation_id": operation_id,
            "status": "PLANNED",
            "actor": actor,
            "created_at": _utc_timestamp(),
            "revisions": records,
        }
        atomic_write_json(journal_path, journal)
        moved: list[tuple[Path, Path]] = []
        staging_roots: set[Path] = set()
        lock_path = audit_root / ".cleanup.lock"
        with _exclusive_cleanup_lock(lock_path):
            try:
                for artifact_ref, analysis in targets:
                    source = self.revision_store.revision_path(
                        topic,
                        artifact_ref,
                        analysis.revision_id,
                    ).parent
                    revisions_root = self.revision_store.revisions_root(
                        topic,
                        artifact_ref,
                    )
                    source = ensure_within_root(source, revisions_root)
                    if is_link_like(source):
                        raise ValidationError("revision directory must not be a link")
                    staging_root = revisions_root / f".{operation_id}"
                    staging_root.mkdir(exist_ok=True)
                    staging_roots.add(staging_root)
                    destination = staging_root / analysis.revision_id
                    os.replace(native_path(source), native_path(destination))
                    moved.append((source, destination))
            except Exception:
                for source, destination in reversed(moved):
                    if destination.exists() and not source.exists():
                        os.replace(native_path(destination), native_path(source))
                for staging_root in staging_roots:
                    try:
                        staging_root.rmdir()
                    except OSError:
                        pass
                raise

            for staging_root in staging_roots:
                shutil.rmtree(native_path(staging_root))
            journal["status"] = "COMMITTED"
            journal["committed_at"] = _utc_timestamp()
            atomic_write_json(journal_path, journal)
            for artifact_ref, analysis in targets:
                hidden = self._load_hidden(topic, artifact_ref)
                if analysis.revision_id in hidden:
                    hidden.remove(analysis.revision_id)
                    atomic_write_json(
                        self._visibility_path(topic, artifact_ref),
                        {
                            "schema_version": 1,
                            "hidden_revision_ids": sorted(hidden),
                        },
                    )
        return records


def _content_lines(content: Any) -> list[str]:
    if isinstance(content, str):
        return content.splitlines()
    return json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).splitlines()


def _string_values(value: Any, key_path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], str]]:
    if isinstance(value, str):
        yield key_path, value
        return
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _string_values(child, (*key_path, str(key)))
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            yield from _string_values(child, (*key_path, str(index)))


def _dependency_kind(path: Path, key_path: tuple[str, ...]) -> str:
    searchable = "/".join((*path.parts, *key_path)).lower()
    last_key = key_path[-1].lower() if key_path else ""
    if "approved" in last_key or path.name == "approved.json":
        return "approved"
    if last_key == "base_revision_id" and path.name == "current.json":
        return "current"
    if last_key == "parent_revision_id" or "provenance" in searchable or "jobs" in searchable:
        return "audit_trail"
    if "fact" in searchable:
        return "fact_check"
    if "validation" in searchable:
        return "validation"
    if "audio" in searchable or "tts" in searchable:
        return "audio"
    if any(token in searchable for token in ("visual", "image", "thumbnail")):
        return "visual"
    if any(token in searchable for token in ("render", "video", "subtitle")):
        return "render"
    if "export" in searchable:
        return "export"
    return "downstream_artifact"


def _dependency_label(kind: str, path: Path, key_path: tuple[str, ...]) -> str:
    label = {
        "approved": "Approved revision pointer",
        "current": "Current draft base",
        "audit_trail": "Audit trail",
        "fact_check": "Fact-check report",
        "validation": "Validation report",
        "audio": "Audio artifact",
        "visual": "Visual artifact",
        "render": "Rendered video",
        "export": "Export package",
        "downstream_artifact": "Downstream artifact",
    }[kind]
    key = ".".join(key_path[-2:])
    return f"{label}{f' ({key})' if key else ''}: {path.stem}"


def _relative_reference_path(path: Path, root: Path, scope: str) -> str:
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        relative = path.name
    return f"{scope}/{relative}"


def _deduplicate_dependencies(
    dependencies: Iterable[RevisionDependency],
) -> list[RevisionDependency]:
    unique: dict[tuple[str, str, str | None], RevisionDependency] = {}
    for dependency in dependencies:
        unique[(dependency.kind, dependency.label, dependency.path)] = dependency
    return list(unique.values())


def _directory_size(path: Path) -> int:
    if not path.is_dir():
        return 0
    total = 0
    for child in path.rglob("*"):
        if child.is_file() and not is_link_like(child):
            try:
                total += child.stat().st_size
            except OSError:
                continue
    return total


def _analysis_fingerprint(analyses: Sequence[dict[str, Any]]) -> str:
    canonical = json.dumps(
        analyses,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )


@contextmanager
def _exclusive_cleanup_lock(path: Path, timeout_seconds: float = 5.0) -> Iterator[None]:
    descriptor: int | None = None
    deadline = time.monotonic() + timeout_seconds
    while descriptor is None:
        try:
            descriptor = os.open(native_path(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            if time.monotonic() >= deadline:
                raise ArtifactConflictError(
                    "timed out waiting for the revision cleanup lock"
                ) from exc
            time.sleep(0.01)
    try:
        os.write(descriptor, str(os.getpid()).encode("ascii"))
        yield
    finally:
        os.close(descriptor)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
