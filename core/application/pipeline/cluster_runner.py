from core.infrastructure.storage.topic_registry import list_topics
from core.pipeline.pipeline import run
from core.infrastructure.logging.logger import log


def run_cluster(cluster_id: str, mock: bool = False):

    topics = list_topics()

    cluster_topics = []

    for topic_id, entry in topics.items():
        if entry.cluster == cluster_id:
            cluster_topics.append((entry.episode or 0, topic_id))

    cluster_topics.sort()

    if not cluster_topics:
        log(f"No topics found for cluster: {cluster_id}")
        return

    log(f"🚀 Running cluster: {cluster_id}")

    for episode, topic_id in cluster_topics:

        log(f"▶ Episode {episode} | {topic_id}")

        run(topic_id, mock=mock)