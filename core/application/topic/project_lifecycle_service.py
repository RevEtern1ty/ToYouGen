from __future__ import annotations

from dataclasses import dataclass

from core.application.topic.topic_initializer import init_topic
from core.application.topic.validation import validate_topic_id
from core.infrastructure.storage.topic_registry import (
    TopicEntry,
    get_topic,
    list_topics,
    update_status,
)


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
