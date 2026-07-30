from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from core.application.delete.delete_service import delete_topic_full
from core.application.topic.topic_initializer import init_topic, slugify
from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.topic_registry import (
    TopicEntry,
    get_topic,
    load_registry,
    list_topics,
    save_registry,
    update_status,
)
from exceptions.validation import ValidationError


ARCHIVED_STATUS = "archived"


@dataclass(frozen=True)
class TopicProjectDTO:
    id: str
    title: str
    status: str
    niche: str | None = None
    cluster: str | None = None
    episode: int | None = None
    created_at: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "niche": self.niche,
            "cluster": self.cluster,
            "episode": self.episode,
            "created_at": self.created_at,
            "is_archived": self.status == ARCHIVED_STATUS,
        }


class ProjectLifecycleService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def list_projects(self) -> list[TopicProjectDTO]:
        return [
            _project_from_entry(topic_id, entry)
            for topic_id, entry in sorted(list_topics().items())
        ]

    def open_project(self, topic: str) -> TopicProjectDTO:
        topic_id = validate_topic_id(topic)
        return _project_from_entry(topic_id, get_topic(topic_id))

    def create_project(
        self,
        topic: str,
        *,
        title: str | None = None,
        status: str = "draft",
        niche: str | None = None,
        cluster: str | None = None,
        episode: int | None = None,
        overwrite: bool = False,
    ) -> TopicProjectDTO:
        topic_dir = init_topic(
            topic,
            title=title,
            status=status,
            niche=niche,
            cluster=cluster,
            episode=episode,
            overwrite=overwrite,
        )
        return self.open_project(topic_dir.name)

    def archive_project(self, topic: str) -> TopicProjectDTO:
        topic_id = validate_topic_id(topic)
        update_status(topic_id, ARCHIVED_STATUS)
        return self.open_project(topic_id)

    def restore_project(self, topic: str) -> TopicProjectDTO:
        topic_id = validate_topic_id(topic)
        project = self.open_project(topic_id)
        if project.status != ARCHIVED_STATUS:
            return project
        update_status(topic_id, "draft")
        return self.open_project(topic_id)

    def rename_project(
        self,
        topic: str,
        new_topic: str,
        *,
        title: str | None = None,
    ) -> TopicProjectDTO:
        topic_id = validate_topic_id(topic)
        new_topic_id = slugify(new_topic)
        if topic_id == new_topic_id:
            return self.open_project(topic_id)

        registry = load_registry()
        if topic_id not in registry:
            raise ValidationError(f"Unknown topic: {topic_id}")
        if new_topic_id in registry:
            raise ValidationError(f"Topic already exists: {new_topic_id}")

        moves: list[tuple[Path, Path]] = []
        for root in (self.data_dir, self.output_dir):
            source = ensure_within_root(root / topic_id, root)
            destination = ensure_within_root(root / new_topic_id, root)
            if destination.exists():
                raise ValidationError(f"Rename destination already exists: {destination}")
            if source.exists():
                moves.append((source, destination))

        completed: list[tuple[Path, Path]] = []
        try:
            for source, destination in moves:
                source.replace(destination)
                completed.append((source, destination))
            entry = registry.pop(topic_id)
            if title:
                entry["title"] = title.strip()
            registry[new_topic_id] = entry
            save_registry(registry)
            self._rewrite_topic_metadata(new_topic_id, title=entry["title"])
        except Exception:
            for source, destination in reversed(completed):
                if destination.exists() and not source.exists():
                    destination.replace(source)
            raise
        return self.open_project(new_topic_id)

    def delete_project(
        self,
        topic: str,
        *,
        yes: bool = False,
        dry_run: bool = False,
    ) -> dict[str, object]:
        return delete_topic_full(topic, yes=yes, dry_run=dry_run)

    def _rewrite_topic_metadata(self, topic: str, *, title: str) -> None:
        path = ensure_within_root(self.data_dir / topic / "topic.yaml", self.data_dir)
        if not path.is_file():
            return
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(payload, dict):
            raise ValidationError(f"Invalid topic metadata: {path}")
        payload["id"] = topic
        payload["title"] = title
        atomic_write_text(
            path,
            yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        )


def _project_from_entry(topic_id: str, entry: TopicEntry) -> TopicProjectDTO:
    return TopicProjectDTO(
        id=topic_id,
        title=entry.title,
        status=entry.status,
        niche=entry.niche,
        cluster=entry.cluster,
        episode=entry.episode,
        created_at=entry.created_at,
    )
