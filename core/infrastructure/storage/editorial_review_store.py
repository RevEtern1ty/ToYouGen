"""Persist editorial reviews associated with a project."""

from __future__ import annotations

from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.editorial import EditorialReview
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.path_policy import ShortIdAllocator
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json


_SHORT_IDS = ShortIdAllocator()


class EditorialReviewStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )

    def save(self, review: EditorialReview) -> Path:
        path = self._review_path(
            review.topic_id,
            review.revision_id,
            review.review_id,
        )
        if path.exists():
            raise FileExistsError(
                f"editorial review already exists: {review.review_id}"
            )
        return atomic_write_json(path, review.to_dict())

    def list(
        self,
        topic_id: str,
        revision_id: str | None = None,
    ) -> list[EditorialReview]:
        root = self._root(topic_id)
        if not root.is_dir():
            return []
        reviews: list[EditorialReview] = []
        for revision_root in sorted(root.iterdir()):
            if not revision_root.is_dir():
                continue
            for path in sorted(revision_root.glob("*.json")):
                review = EditorialReview.from_dict(read_json(path))
                if revision_id is None or review.revision_id == revision_id:
                    reviews.append(review)
        return sorted(
            reviews,
            key=lambda item: (item.created_at, item.review_id),
        )

    def _review_path(
        self,
        topic_id: str,
        revision_id: str,
        review_id: str,
    ) -> Path:
        return ensure_within_root(
            self._root(topic_id)
            / _SHORT_IDS.allocate(revision_id, prefix="v")
            / f"{_SHORT_IDS.allocate(review_id, prefix='r')}.json",
            self.output_dir,
        )

    def _root(self, topic_id: str) -> Path:
        validate_topic_id(topic_id)
        return ensure_within_root(
            self.output_dir / topic_id / ".q" / "f" / "_" / "e",
            self.output_dir,
        )
