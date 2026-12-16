"""Run an ordered group of related topics and report their combined result."""

from dataclasses import dataclass

from core.application.common.timeout import StepTimeout
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import list_topics
from core.pipeline.pipeline import run
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.result import PipelineResult
from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ClusterTopicResult:
    topic: str
    episode: int
    success: bool
    pipeline_result: PipelineResult | None = None
    error: str | None = None


@dataclass(frozen=True)
class ClusterRunResult:
    cluster: str
    topics: tuple[ClusterTopicResult, ...]

    def is_success(self) -> bool:
        return bool(self.topics) and all(item.success for item in self.topics)


def run_cluster(
    cluster_id: str,
    mock: bool = False,
    product: str = DEFAULT_PRODUCT,
    *,
    fail_fast: bool | None = None,
    dry_run: bool = False,
    resume_from: str | None = None,
    until_step: str | None = None,
) -> ClusterRunResult:
    topics = list_topics()
    cluster_topics = sorted(
        (entry.episode or 0, topic_id)
        for topic_id, entry in topics.items()
        if entry.cluster == cluster_id
    )

    if not cluster_topics:
        raise ValidationError(f"No topics found for cluster: {cluster_id}")

    log(f"Running cluster: {cluster_id}")
    results: list[ClusterTopicResult] = []

    for episode, topic_id in cluster_topics:
        log(f"Episode {episode} | {topic_id}")
        try:
            pipeline_result = run(
                topic_id,
                mock=mock,
                product=product,
                fail_fast=fail_fast,
                dry_run=dry_run,
                resume_from=resume_from,
                until_step=until_step,
            )
        except StepTimeout as exc:
            results.append(
                ClusterTopicResult(
                    topic=topic_id,
                    episode=episode,
                    success=False,
                    error=str(exc),
                )
            )
            log(
                "Cluster stopped after step timeout | "
                f"topic={topic_id} | error={exc}"
            )
            break
        except ToYouGenError as exc:
            results.append(
                ClusterTopicResult(
                    topic=topic_id,
                    episode=episode,
                    success=False,
                    error=str(exc),
                )
            )
            log(f"Cluster topic failed | topic={topic_id} | error={exc}")
            continue

        results.append(
            ClusterTopicResult(
                topic=topic_id,
                episode=episode,
                success=pipeline_result.is_success(),
                pipeline_result=pipeline_result,
            )
        )

    return ClusterRunResult(cluster=cluster_id, topics=tuple(results))
