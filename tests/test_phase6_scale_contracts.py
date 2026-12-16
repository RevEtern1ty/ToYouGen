"""Exercise workflow behavior on larger project collections."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from time import perf_counter

from core.application.export.first_video_export_service import _sha256_file
from core.application.operator.backup_service import BackupService
from core.application.operator.settings_service import OperatorSettingsService
from core.domain.rendering import (
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from core.infrastructure.storage.topic_registry import save_registry


_FIXTURE_SHA256 = hashlib.sha256(b"phase-6-scale-fixture").hexdigest()
_CREATED_AT = "2026-08-01T00:00:00Z"


def test_one_hour_render_plan_with_100_scenes_is_bounded() -> None:
    started = perf_counter()
    plan = RenderPlan(
        topic="one_hour_scale",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scene_plan",
        request=RenderRequest(topic="one_hour_scale"),
        scenes=tuple(_render_scene(index) for index in range(100)),
        total_duration_sec=3600.0,
        created_at=_CREATED_AT,
    )
    encoded = json.dumps(plan.to_dict(), separators=(",", ":")).encode("utf-8")
    elapsed_ms = (perf_counter() - started) * 1000

    assert plan.scenes[-1].end_sec == 3600.0
    assert len(plan.scenes) == 100
    assert len(encoded) < 1_000_000
    assert elapsed_ms < 500, elapsed_ms


def test_large_export_hash_and_backup_are_streamed_and_verified(
    tmp_path: Path,
) -> None:
    topic = "large_backup_scale"
    data_dir = tmp_path / "data" / topic
    data_dir.mkdir(parents=True)
    large_file = data_dir / "large-export-fixture.bin"
    with large_file.open("wb") as stream:
        stream.truncate(128 * 1024 * 1024)
    first_digest = _sha256_file(large_file)
    assert first_digest == _sha256_file(large_file)

    topics_file = tmp_path / "topics.yaml"
    save_registry(
        {
            topic: {
                "title": "Large Backup Scale",
                "status": "draft",
                "created_at": _CREATED_AT,
            }
        },
        topics_file,
    )
    settings = OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "data" / ".toyougen" / "settings.json",
        secrets_path=tmp_path / "data" / ".toyougen" / "secrets.json",
    )
    backups = BackupService(settings, topics_file=topics_file)

    created = backups.create_project_backup(topic)
    inspected = backups.inspect_backup(created["backup_id"])

    assert created["checksum_verified"] is True
    assert inspected["checksum_verified"] is True
    assert inspected["uncompressed_size_bytes"] >= large_file.stat().st_size
    assert inspected["file_count"] >= 1


def _render_scene(index: int) -> SceneRenderPlan:
    scene_id = f"scene_{index:03d}"
    start = float(index * 36)
    end = start + 36.0
    text = f"Narration for {scene_id}."
    return SceneRenderPlan(
        scene_id=scene_id,
        scene_revision_id=f"rev_scene_{index:03d}",
        scene_script_revision_id=f"rev_script_{index:03d}",
        audio_revision_id=f"audio_{index:03d}",
        audio_sha256=_FIXTURE_SHA256,
        audio_path=f"audio/{scene_id}.wav",
        start_sec=start,
        end_sec=end,
        target_duration_sec=36.0,
        visual_allocations=(
            VisualAllocation(
                slot_kind="primary",
                media_type="placeholder",
                asset_revision_id=None,
                content_sha256=_FIXTURE_SHA256,
                source_path=None,
                start_sec=start,
                end_sec=end,
                duration_sec=36.0,
                effect="static",
            ),
        ),
        subtitle_segments=(
            SubtitleSegment(
                sequence=index + 1,
                scene_id=scene_id,
                start_sec=start,
                end_sec=end,
                text=text,
                text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                timing_source="scene_duration",
            ),
        ),
        transition="none",
        transition_duration_sec=0.0,
    )
