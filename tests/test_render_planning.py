"""Check scene timing and media choices in generated render plans."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from core.application.rendering import RenderPlanService
from core.domain.rendering import RenderProfile, RenderRequest
from exceptions.validation import ValidationError


TOPIC = "render_demo"
FINAL_ID = "rev_final_render"
SCENE_PLAN_ID = "rev_scene_plan_render"
NOW = datetime(2026, 7, 31, tzinfo=timezone.utc)


class _RevisionStore:
    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = texts

    def load_revision(self, topic, artifact_ref, revision_id):
        del topic, revision_id
        return SimpleNamespace(content={"narration": self.texts[artifact_ref.item_id]})


class _Workspace:
    def __init__(self, root: Path, texts: dict[str, str]) -> None:
        self.data_dir = root / "data"
        self.output_dir = root / "output"
        self.editor = SimpleNamespace(revision_store=_RevisionStore(texts))
        self.texts = texts

    def get_workspace(self, topic: str):
        assert topic == TOPIC
        scenes = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                summary=SimpleNamespace(approved_revision_id=f"rev_scene_{scene_id}"),
            )
            for scene_id in self.texts
        )
        scripts = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                summary=SimpleNamespace(approved_revision_id=f"rev_script_{scene_id}"),
            )
            for scene_id in self.texts
        )
        return SimpleNamespace(
            final_script=SimpleNamespace(
                summary=SimpleNamespace(approved_revision_id=FINAL_ID)
            ),
            scenes=SimpleNamespace(
                scenes=scenes,
                scene_plan_summary=SimpleNamespace(
                    approved_revision_id=SCENE_PLAN_ID
                ),
            ),
            scene_scripts=scripts,
        )


class _AudioStore:
    def __init__(self, root: Path, texts: dict[str, str]) -> None:
        self.root = root
        self.texts = texts
        self.paths: dict[str, Path] = {}
        for scene_id in texts:
            path = root / f"{scene_id}.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"RIFF-render-fixture")
            self.paths[scene_id] = path

    def load_manifest(self, topic: str):
        assert topic == TOPIC
        cursor = 0.0
        segments = []
        for index, (scene_id, text) in enumerate(self.texts.items(), start=1):
            duration = 4.0 + index
            segments.append(
                {
                    "scene_id": scene_id,
                    "audio_revision_id": f"audio_{scene_id}",
                    "duration_sec": duration,
                    "start_sec": cursor,
                    "end_sec": cursor + duration,
                    "text": text,
                }
            )
            cursor += duration
        return {
            "final_script_revision_id": FINAL_ID,
            "segments": segments,
        }

    def selection(self, topic: str, scene_id: str):
        assert topic == TOPIC
        return {"approved_revision_id": f"audio_{scene_id}"}

    def load_revision(self, topic: str, revision_id: str):
        assert topic == TOPIC
        scene_id = revision_id.removeprefix("audio_")
        text = self.texts[scene_id]
        alignment = None
        if scene_id == "scene_one":
            alignment = {
                "character_start_times_seconds": [0.1, 0.2],
                "character_end_times_seconds": [3.8, 4.7],
            }
        return SimpleNamespace(
            final_script_revision_id=FINAL_ID,
            scene_script_revision_id=f"rev_script_{scene_id}",
            text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            audio_sha256=hashlib.sha256(self.paths[scene_id].read_bytes()).hexdigest(),
            alignment=alignment,
        )

    def audio_path(self, topic: str, revision):
        del topic
        scene_id = revision.scene_script_revision_id.removeprefix("rev_script_")
        return self.paths[scene_id]


class _VisualStore:
    def __init__(self, root: Path, *, missing_scene: str | None = None) -> None:
        self.root = root
        self.missing_scene = missing_scene
        self.paths: dict[str, Path] = {}
        for scene_id in ("scene_one", "scene_two"):
            for slot_kind in ("primary", "detail"):
                revision_id = f"visual_{scene_id}_{slot_kind}"
                path = root / f"{revision_id}.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(revision_id.encode("ascii"))
                self.paths[revision_id] = path

    def load_manifest(self, topic: str):
        assert topic == TOPIC
        slots = []
        for scene_id in ("scene_one", "scene_two"):
            if scene_id == self.missing_scene:
                continue
            kinds = ("primary", "detail") if scene_id == "scene_one" else ("primary",)
            for slot_kind in kinds:
                slots.append(
                    {
                        "scene_id": scene_id,
                        "slot_kind": slot_kind,
                        "approved_revision_id": f"visual_{scene_id}_{slot_kind}",
                    }
                )
        return {
            "final_script_revision_id": FINAL_ID,
            "coverage_ready": self.missing_scene is None,
            "slots": slots,
            "assets": [],
        }

    def load_asset(self, topic: str, revision_id: str):
        assert topic == TOPIC
        _, scene_id, scene_number, slot_kind = revision_id.split("_")
        full_scene_id = f"{scene_id}_{scene_number}"
        payload = self.paths[revision_id].read_bytes()
        return SimpleNamespace(
            scene_id=full_scene_id,
            scene_script_revision_id=f"rev_script_{full_scene_id}",
            media_type="image",
            asset_revision_id=revision_id,
            content_sha256=hashlib.sha256(payload).hexdigest(),
        )

    def load_validation(self, topic: str, revision_id: str):
        assert topic == TOPIC
        assert revision_id in self.paths
        return SimpleNamespace(valid=True)

    def asset_path(self, topic: str, revision):
        del topic
        return self.paths[revision.asset_revision_id]


def _service(tmp_path: Path, *, missing_scene: str | None = None) -> RenderPlanService:
    texts = {
        "scene_one": "The opening follows verified evidence.",
        "scene_two": "The conclusion connects evidence to action.",
    }
    return RenderPlanService(
        workspace_service=_Workspace(tmp_path, texts),
        audio_store=_AudioStore(tmp_path / "audio", texts),
        visual_store=_VisualStore(tmp_path / "visuals", missing_scene=missing_scene),
        clock=lambda: NOW,
    )


def test_youtube_profile_is_conservative_1080p() -> None:
    profile = RenderProfile()

    assert profile.profile_id == "youtube_1080p"
    assert (profile.width, profile.height, profile.aspect_ratio) == (1920, 1080, "16:9")
    assert profile.video_codec == "libx264"
    assert profile.audio_codec == "aac"


def test_render_plan_is_deterministic_and_revision_bound(tmp_path: Path) -> None:
    service = _service(tmp_path)
    request = RenderRequest(topic=TOPIC, motion_preset="slow_zoom")

    first = service.build(TOPIC, request)
    second = service.build(TOPIC, request)

    assert first.plan_sha256 == second.plan_sha256
    assert first.plan_id == second.plan_id
    assert first.final_script_revision_id == FINAL_ID
    assert first.scene_plan_revision_id == SCENE_PLAN_ID
    assert first.total_duration_sec == 11.0
    assert first.effective_render_spec is not None
    assert first.effective_render_spec["topic_id"] == TOPIC
    assert first.effective_render_spec["max_duration_sec"] == 600
    assert first.effective_render_spec["spec_sha256"]
    assert [scene.scene_id for scene in first.scenes] == ["scene_one", "scene_two"]
    assert first.scenes[0].subtitle_segments[0].timing_source == "provider_alignment"
    assert first.scenes[1].subtitle_segments[0].timing_source == "scene_duration"


def test_source_anchors_never_reach_render_subtitles(tmp_path: Path) -> None:
    source_texts = {
        "scene_one": "The opening [source:source_001] follows evidence.",
        "scene_two": "The conclusion [source:source_002] supports action.",
    }
    viewer_texts = {
        "scene_one": "The opening follows evidence.",
        "scene_two": "The conclusion supports action.",
    }
    service = RenderPlanService(
        workspace_service=_Workspace(tmp_path, source_texts),
        audio_store=_AudioStore(tmp_path / "audio", viewer_texts),
        visual_store=_VisualStore(tmp_path / "visuals"),
        clock=lambda: NOW,
    )

    plan = service.build(TOPIC)
    subtitles = [
        segment.text
        for scene in plan.scenes
        for segment in scene.subtitle_segments
    ]

    assert subtitles == list(viewer_texts.values())
    assert all("[source:" not in text for text in subtitles)


def test_render_plan_enforces_effective_maximum_duration(tmp_path: Path) -> None:
    service = _service(tmp_path)
    topic_root = service.workspace.data_dir / TOPIC
    topic_root.mkdir(parents=True, exist_ok=True)
    (topic_root / "config.yaml").write_text(
        yaml.safe_dump({"video": {"max_duration_sec": 10}}),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="video.max_duration_sec"):
        service.build(TOPIC)


def test_visual_duration_is_allocated_without_gaps(tmp_path: Path) -> None:
    plan = _service(tmp_path).build(TOPIC)
    allocations = plan.scenes[0].visual_allocations

    assert len(allocations) == 2
    assert allocations[0].slot_kind == "primary"
    assert allocations[1].slot_kind == "detail"
    assert allocations[0].start_sec == plan.scenes[0].start_sec
    assert allocations[0].end_sec == allocations[1].start_sec
    assert allocations[1].end_sec == plan.scenes[0].end_sec
    assert sum(item.duration_sec for item in allocations) == pytest.approx(5.0)


def test_missing_visual_blocks_or_requires_explicit_placeholder(tmp_path: Path) -> None:
    service = _service(tmp_path, missing_scene="scene_two")

    with pytest.raises(ValidationError, match="coverage is incomplete"):
        service.build(TOPIC)

    plan = service.build(TOPIC, RenderRequest(topic=TOPIC, placeholder_mode=True))
    placeholder = plan.scenes[1].visual_allocations[0]
    assert placeholder.media_type == "placeholder"
    assert placeholder.source_path is None
    assert placeholder.asset_revision_id is None


def test_request_rejects_unknown_motion_and_topic_mismatch(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="motion_preset"):
        RenderRequest(topic=TOPIC, motion_preset="random")
    with pytest.raises(ValidationError, match="does not match"):
        _service(tmp_path).build("other", RenderRequest(topic=TOPIC))
