"""Check workspace reads against the expected performance limits."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from core.application.workspace import TopicWorkspaceService
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
    ArtifactSource,
    ArtifactStatus,
    calculate_content_sha256,
)
from core.domain.prompts import PromptScope
from core.infrastructure.storage.revision_store import RevisionStore
from core.infrastructure.storage.topic_registry import TopicEntry


TOPIC = "workspace_scale"
CREATED_AT = "2026-08-01T00:00:00Z"


class _Prompts:
    def get_active_template(self, topic_id, stage):
        return SimpleNamespace(
            prompt_revision_id=f"prompt_{stage.value}",
            scope=PromptScope.DEFAULT,
            name=f"{stage.value} prompt",
            description="Scale fixture prompt.",
            content_sha256="0" * 64,
            variable_schema={},
        )


def test_workspace_has_bounded_p95_with_100_scenes_and_1000_revisions(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    (data_dir / TOPIC).mkdir(parents=True)
    store = RevisionStore(output_dir)
    scene_plan = {
        "topic": TOPIC,
        "scenes": [_scene(index) for index in range(100)],
    }
    _save_revision(
        store,
        ArtifactRef(ArtifactKind.OUTLINE),
        "rev_outline",
        {"topic": TOPIC, "title": "Scale outline", "sections": []},
    )
    _save_revision(
        store,
        ArtifactRef(ArtifactKind.SCENE_PLAN),
        "rev_scene_plan",
        scene_plan,
    )
    _save_revision(
        store,
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        "rev_final",
        "Scale fixture final script.",
    )
    for scene_index in range(100):
        scene_id = f"scene_{scene_index:03d}"
        _save_revision(
            store,
            ArtifactRef(ArtifactKind.SCENE, scene_id),
            f"rev_scene_{scene_index:03d}",
            _scene(scene_index),
        )
        for revision_index in range(9):
            _save_revision(
                store,
                ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
                f"rev_script_{scene_index:03d}_{revision_index:02d}",
                {
                    "id": scene_id,
                    "title": f"Scene {scene_index:03d}",
                    "narration": (
                        f"Scene {scene_index:03d} revision {revision_index:02d} "
                        "contains bounded scale-fixture narration."
                    ),
                    "status": "draft",
                },
            )
    service = TopicWorkspaceService(
        data_dir=data_dir,
        output_dir=output_dir,
        topic_loader=lambda topic_id: TopicEntry(
            title="Workspace Scale",
            status="draft",
            created_at=CREATED_AT,
        ),
        prompt_service=_Prompts(),
    )

    service.get_workspace(TOPIC)
    measurements: list[float] = []
    payload: dict = {}
    for _ in range(7):
        started = perf_counter()
        payload = service.get_workspace(TOPIC).to_dict()
        measurements.append((perf_counter() - started) * 1000)

    ordered = sorted(measurements)
    p95_ms = ordered[max(0, int(len(ordered) * 0.95) - 1)]
    assert len(payload["scenes"]["scenes"]) == 100
    assert len(payload["scene_scripts"]) == 100
    assert sum(
        item["revision_count"] for item in payload["artifact_summaries"]
    ) >= 1000
    assert p95_ms < 250, {
        "median_ms": median(measurements),
        "p95_ms": p95_ms,
        "samples_ms": measurements,
    }
    assert len(json.dumps(payload).encode("utf-8")) < 2_000_000


def _scene(index: int) -> dict:
    return {
        "id": f"scene_{index:03d}",
        "section_id": "section_001",
        "order": index + 1,
        "title": f"Scene {index:03d}",
        "narration_goal": "Advance the scale fixture.",
        "narration": "",
        "duration_sec_estimate": 10,
        "visual_summary": "A bounded scale-fixture visual.",
        "mood": "neutral",
        "image_count": 1,
        "fact_claim_ids": [],
        "status": "planned",
        "beats": [],
    }


def _save_revision(
    store: RevisionStore,
    artifact_ref: ArtifactRef,
    revision_id: str,
    content: object,
) -> None:
    store.save_revision(
        TOPIC,
        ArtifactRevision(
            revision_id=revision_id,
            topic_id=TOPIC,
            artifact_ref=artifact_ref,
            source=ArtifactSource.GENERATED,
            created_at=datetime.now(timezone.utc).isoformat(),
            content_sha256=calculate_content_sha256(content),
            content=content,
            status=ArtifactStatus.GENERATED,
        ),
    )
