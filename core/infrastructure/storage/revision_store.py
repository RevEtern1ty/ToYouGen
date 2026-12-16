"""Write immutable revisions and retrieve the history of an artifact."""

from __future__ import annotations

import os
import stat
from datetime import datetime
from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.errors import ArtifactIntegrityError
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.path_policy import make_parents, native_path
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


REVISION_FILE_NAME = "revision.json"


class RevisionStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self._revision_list_cache: dict[
            Path,
            tuple[int, tuple[str, ...], tuple[ArtifactRevision, ...]],
        ] = {}

    def save_revision(self, topic: str, revision: ArtifactRevision) -> Path:
        artifact_paths.validate_storage_id(revision.revision_id, "revision_id")
        self._validate_record_context(topic, revision.artifact_ref, revision.topic_id)
        revisions_root = self.revisions_root(topic, revision.artifact_ref)
        make_parents(revisions_root)
        revision_dir = revisions_root / revision.revision_id
        try:
            os.mkdir(native_path(revision_dir))
        except FileExistsError as exc:
            raise FileExistsError(
                f"Revision already exists: {revision.revision_id}"
            ) from exc

        path = revision_dir / REVISION_FILE_NAME
        try:
            written = atomic_write_json(path, revision.to_dict())
        except Exception:
            if path.exists():
                path.unlink()
            try:
                revision_dir.rmdir()
            except OSError:
                pass
            raise
        self._revision_list_cache.pop(revisions_root, None)
        return written

    def load_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ArtifactRevision:
        path = self.revision_path(topic, artifact_ref, revision_id)
        return self._load_revision_path(
            topic,
            artifact_ref,
            revision_id,
            path,
        )

    def _load_revision_path(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        path: Path,
    ) -> ArtifactRevision:
        revision = ArtifactRevision.from_dict(read_json(path))
        self._validate_record_context(topic, artifact_ref, revision.topic_id)
        if revision.artifact_ref != artifact_ref:
            raise ArtifactIntegrityError(
                f"revision artifact identity does not match its storage path: {path}"
            )
        if revision.revision_id != revision_id:
            raise ArtifactIntegrityError(
                f"revision_id does not match its storage path: {path}"
            )
        return revision

    def list_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRevision]:
        root = self.revisions_root(topic, artifact_ref)
        try:
            root_stat = root.stat()
        except FileNotFoundError:
            return []
        if not stat.S_ISDIR(root_stat.st_mode):
            raise ValidationError(f"Revision root is not a directory: {root}")

        cached = self._revision_list_cache.get(root)
        if cached is not None and cached[0] == root_stat.st_mtime_ns:
            return list(cached[2])

        revision_ids = _revision_directory_ids(root)
        if cached is not None and cached[1] == revision_ids:
            self._revision_list_cache[root] = (
                root_stat.st_mtime_ns,
                revision_ids,
                cached[2],
            )
            return list(cached[2])

        revisions: list[ArtifactRevision] = []
        for revision_id in revision_ids:
            artifact_paths.validate_storage_id(
                revision_id,
                "revision_id",
            )
            revision_dir = root / revision_id
            path = revision_dir / REVISION_FILE_NAME
            if not path.is_file():
                raise ArtifactIntegrityError(
                    f"revision directory is missing {REVISION_FILE_NAME}: "
                    f"{revision_dir}"
                )
            revisions.append(
                self._load_revision_path(
                    topic,
                    artifact_ref,
                    revision_id,
                    path,
                )
            )
        ordered = tuple(
            sorted(
                revisions,
                key=_revision_sort_key,
            )
        )
        self._revision_list_cache[root] = (
            root_stat.st_mtime_ns,
            revision_ids,
            ordered,
        )
        return list(ordered)

    def has_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> bool:
        root = self.revisions_root(topic, artifact_ref)
        try:
            root_stat = root.stat()
        except FileNotFoundError:
            return False
        if not stat.S_ISDIR(root_stat.st_mode):
            raise ValidationError(f"Revision root is not a directory: {root}")

        cached = self._revision_list_cache.get(root)
        if cached is not None and cached[0] == root_stat.st_mtime_ns:
            return bool(cached[2])

        revision_ids = _revision_directory_ids(root)
        if cached is not None and cached[1] == revision_ids:
            self._revision_list_cache[root] = (
                root_stat.st_mtime_ns,
                revision_ids,
                cached[2],
            )
            return bool(cached[2])
        for revision_id in revision_ids:
            revision_dir = root / revision_id
            if not (revision_dir / REVISION_FILE_NAME).is_file():
                raise ArtifactIntegrityError(
                    f"revision directory is missing {REVISION_FILE_NAME}: "
                    f"{revision_dir}"
                )
            return True
        return False

    def revision_path(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> Path:
        artifact_paths.validate_storage_id(revision_id, "revision_id")
        return artifact_paths.artifact_child_path(
            self.output_dir,
            topic,
            artifact_ref,
            "revisions",
            revision_id,
            REVISION_FILE_NAME,
        )

    def revisions_root(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return artifact_paths.artifact_child_path(
            self.output_dir,
            topic,
            artifact_ref,
            "revisions",
        )

    @staticmethod
    def _validate_record_context(
        topic: str,
        artifact_ref: ArtifactRef,
        record_topic: str,
    ) -> None:
        topic_id = validate_topic_id(topic)
        if record_topic != topic_id:
            raise ArtifactIntegrityError(
                f"record topic_id '{record_topic}' does not match '{topic_id}'"
            )


def _revision_sort_key(revision: ArtifactRevision) -> tuple[datetime, str]:
    created_at = datetime.fromisoformat(
        revision.created_at.replace("Z", "+00:00")
    )
    return created_at, revision.revision_id


def _revision_directory_ids(root: Path) -> tuple[str, ...]:
    with os.scandir(root) as entries:
        return tuple(
            sorted(
                entry.name
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
            )
        )
