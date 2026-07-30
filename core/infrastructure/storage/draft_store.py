from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from core.domain.artifacts.draft import DRAFT_CURRENT_ID, ArtifactDraft
from core.domain.artifacts.errors import ArtifactConflictError, ArtifactIntegrityError
from core.domain.artifacts.revision import ArtifactRef
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.io import read_json


class DraftStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_current_draft(self, topic: str, draft: ArtifactDraft) -> Path:
        self._validate_draft(topic, draft)
        return atomic_write_json(
            self.current_draft_path(topic, draft.artifact_ref),
            draft.to_dict(),
        )

    def compare_and_swap_current_draft(
        self,
        topic: str,
        draft: ArtifactDraft,
        *,
        expected_content_sha256: str | None,
    ) -> Path:
        self._validate_draft(topic, draft)
        path = self.current_draft_path(topic, draft.artifact_ref)
        with _exclusive_draft_lock(path):
            if path.exists():
                current = self.load_current_draft(topic, draft.artifact_ref)
                if expected_content_sha256 is None:
                    raise ArtifactConflictError(
                        "draft already exists; expected current content hash is required"
                    )
                if current.current_content_sha256 != expected_content_sha256:
                    raise ArtifactConflictError(
                        "draft changed since it was loaded"
                    )
            elif expected_content_sha256 is not None:
                raise ArtifactConflictError(
                    "draft no longer exists at the expected version"
                )
            return atomic_write_json(path, draft.to_dict())

    def load_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactDraft:
        path = self.current_draft_path(topic, artifact_ref)
        draft = ArtifactDraft.from_dict(read_json(path))
        if draft.topic_id != topic or draft.artifact_ref != artifact_ref:
            raise ArtifactIntegrityError(
                f"draft identity does not match its storage path: {path}"
            )
        return draft

    def current_draft_path(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return self.drafts_root(topic, artifact_ref) / "current.json"

    def drafts_root(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return (
            artifact_paths.artifact_root(self.output_dir, topic, artifact_ref)
            / "drafts"
        )

    @staticmethod
    def _validate_draft(topic: str, draft: ArtifactDraft) -> None:
        if draft.draft_id != DRAFT_CURRENT_ID:
            raise ValueError(f"current draft id must be {DRAFT_CURRENT_ID}")
        if draft.topic_id != topic:
            raise ArtifactIntegrityError(
                f"draft topic_id '{draft.topic_id}' does not match '{topic}'"
            )


@contextmanager
def _exclusive_draft_lock(path: Path, timeout_seconds: float = 5.0) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / ".current.lock"
    deadline = time.monotonic() + timeout_seconds
    descriptor: int | None = None
    while descriptor is None:
        try:
            descriptor = os.open(
                lock_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            if time.monotonic() >= deadline:
                raise ArtifactConflictError(
                    "timed out waiting for the current draft lock"
                ) from exc
            time.sleep(0.01)
    try:
        os.write(descriptor, str(os.getpid()).encode("ascii"))
        yield
    finally:
        os.close(descriptor)
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass
