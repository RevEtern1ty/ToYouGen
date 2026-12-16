"""Save reviews of the promises made by titles and thumbnails."""

from __future__ import annotations

from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.thumbnail_hypotheses import ThumbnailPromiseReview
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.path_policy import ShortIdAllocator
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json


_SHORT_IDS = ShortIdAllocator()


class ThumbnailPromiseReviewStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save(self, review: ThumbnailPromiseReview) -> Path:
        path = ensure_within_root(
            self._root(review.topic)
            / f"{_SHORT_IDS.allocate(review.review_id, prefix='r')}.json",
            self.output_dir,
        )
        if path.exists():
            raise FileExistsError(
                f"thumbnail promise review already exists: {review.review_id}"
            )
        return atomic_write_json(path, review.to_dict())

    def list(self, topic: str) -> list[ThumbnailPromiseReview]:
        root = self._root(topic)
        if not root.is_dir():
            return []
        reviews = [
            ThumbnailPromiseReview.from_dict(read_json(path))
            for path in sorted(root.glob("*.json"))
        ]
        return sorted(reviews, key=lambda item: (item.created_at, item.review_id))

    def _root(self, topic: str) -> Path:
        validate_topic_id(topic)
        return ensure_within_root(
            self.output_dir / topic / ".q" / "t" / "p",
            self.output_dir,
        )
