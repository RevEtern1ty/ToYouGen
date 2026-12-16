"""Build a scene timeline from selected visuals, narration and render settings."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Callable

from core.application.audio import AudioStore
from core.application.config.effective_spec_service import effective_render_spec
from core.application.visuals import VisualStore
from core.application.workspace import TopicWorkspaceService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.rendering import (
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from core.production.content.editorial_rubric import strip_source_anchors
from exceptions.validation import ValidationError


_SLOT_ORDER = {"primary": 0, "secondary": 1, "detail": 2, "transition": 3}
_PLACEHOLDER_SHA256 = hashlib.sha256(b"toyougen-render-placeholder-v1").hexdigest()


class RenderPlanService:
    def __init__(
        self,
        *,
        workspace_service: TopicWorkspaceService | None = None,
        audio_store: AudioStore | None = None,
        visual_store: VisualStore | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.workspace = workspace_service or TopicWorkspaceService()
        self.audio_store = audio_store or AudioStore(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
        )
        self.visual_store = visual_store or VisualStore(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
        )
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def build(
        self,
        topic: str,
        request: RenderRequest | None = None,
    ) -> RenderPlan:
        selected = request or RenderRequest(topic=topic)
        if selected.topic != topic:
            raise ValidationError("render request topic does not match")
        workspace = self.workspace.get_workspace(topic)
        final_id = workspace.final_script.summary.approved_revision_id
        if not isinstance(final_id, str):
            raise ValidationError("approved final script is required for rendering")
        scene_plan_id = workspace.scenes.scene_plan_summary.approved_revision_id
        if not isinstance(scene_plan_id, str):
            raise ValidationError("approved scene plan is required for rendering")
        audio_manifest = self._audio_manifest(topic, final_id)
        visual_manifest = self._visual_manifest(
            topic,
            final_id,
            allow_missing=selected.placeholder_mode,
        )
        audio_segments = _unique_by_scene(
            audio_manifest.get("segments"),
            "audio manifest",
        )
        visual_slots = _approved_visual_slots(visual_manifest)
        script_by_scene = {
            script.scene_id: script for script in workspace.scene_scripts
        }
        planned: list[SceneRenderPlan] = []
        cursor = 0.0
        subtitle_sequence = 1
        for scene_index, scene in enumerate(workspace.scenes.scenes):
            scene_id = scene.scene_id
            scene_revision_id = scene.summary.approved_revision_id
            if not isinstance(scene_revision_id, str):
                raise ValidationError(f"scene is not approved: {scene_id}")
            script = script_by_scene.get(scene_id)
            script_id = (
                script.summary.approved_revision_id if script is not None else None
            )
            if not isinstance(script_id, str):
                raise ValidationError(f"scene script is not approved: {scene_id}")
            narration = self._approved_narration(topic, scene_id, script_id)
            audio_segment = audio_segments.get(scene_id)
            if audio_segment is None:
                raise ValidationError(f"approved audio is missing: {scene_id}")
            audio_revision_id = audio_segment.get("audio_revision_id")
            if not isinstance(audio_revision_id, str):
                raise ValidationError(f"audio revision ID is invalid: {scene_id}")
            selection = self.audio_store.selection(topic, scene_id)
            if selection.get("approved_revision_id") != audio_revision_id:
                raise ValidationError(f"audio manifest is not the approved selection: {scene_id}")
            audio_revision = self.audio_store.load_revision(topic, audio_revision_id)
            if audio_revision.final_script_revision_id != final_id:
                raise ValidationError(f"audio is stale for final script: {scene_id}")
            if audio_revision.scene_script_revision_id != script_id:
                raise ValidationError(f"audio is stale for scene script: {scene_id}")
            narration_sha256 = hashlib.sha256(narration.encode("utf-8")).hexdigest()
            if audio_revision.text_sha256 != narration_sha256:
                raise ValidationError(f"audio text does not match approved script: {scene_id}")
            duration = _positive_float(
                audio_segment.get("duration_sec"),
                f"audio duration for {scene_id}",
            )
            transition = "none" if scene_index == 0 else selected.transition
            transition_duration = (
                0.0
                if transition == "none"
                else min(
                    selected.transition_duration_sec,
                    round(duration / 4.0, 4),
                )
            )
            start = round(max(0.0, cursor - transition_duration), 4)
            end = round(start + duration, 4)
            allocations = self._visual_allocations(
                topic,
                scene_id,
                script_id,
                visual_slots.get(scene_id, ()),
                start,
                end,
                selected,
            )
            subtitle = _subtitle_segment(
                subtitle_sequence,
                scene_id,
                narration,
                start,
                end,
                audio_revision.alignment,
            )
            planned.append(
                SceneRenderPlan(
                    scene_id=scene_id,
                    scene_revision_id=scene_revision_id,
                    scene_script_revision_id=script_id,
                    audio_revision_id=audio_revision_id,
                    audio_sha256=audio_revision.audio_sha256,
                    audio_path=str(self.audio_store.audio_path(topic, audio_revision)),
                    start_sec=start,
                    end_sec=end,
                    target_duration_sec=round(end - start, 4),
                    visual_allocations=allocations,
                    subtitle_segments=(subtitle,),
                    transition=transition,
                    transition_duration_sec=transition_duration,
                )
            )
            subtitle_sequence += 1
            cursor = end
        if set(audio_segments) != {scene.scene_id for scene in planned}:
            raise ValidationError("audio manifest contains inactive scene segments")
        render_spec = effective_render_spec(
            topic,
            selected,
            data_dir=self.workspace.data_dir,
        )
        plan = RenderPlan(
            topic=topic,
            final_script_revision_id=final_id,
            scene_plan_revision_id=scene_plan_id,
            request=selected,
            scenes=tuple(planned),
            total_duration_sec=round(cursor, 4),
            created_at=self._timestamp(),
            effective_render_spec=render_spec.to_dict(),
        )
        maximum = render_spec.max_duration_sec
        if plan.total_duration_sec > maximum:
            raise ValidationError(
                "render duration exceeds video.max_duration_sec: "
                f"{plan.total_duration_sec:g} > {maximum} seconds"
            )
        return plan

    def _audio_manifest(self, topic: str, final_id: str) -> dict[str, Any]:
        value = self.audio_store.load_manifest(topic)
        if not isinstance(value, dict):
            raise ValidationError("approved audio manifest is required for rendering")
        if value.get("final_script_revision_id") != final_id:
            raise ValidationError("audio manifest is stale for final script")
        return value

    def _visual_manifest(
        self,
        topic: str,
        final_id: str,
        *,
        allow_missing: bool,
    ) -> dict[str, Any]:
        value = self.visual_store.load_manifest(topic)
        if value is None and allow_missing:
            return {"slots": [], "assets": [], "coverage_ready": False}
        if not isinstance(value, dict):
            raise ValidationError("approved visual manifest is required for rendering")
        if value.get("final_script_revision_id") != final_id:
            raise ValidationError("visual manifest is stale for final script")
        if value.get("coverage_ready") is not True and not allow_missing:
            raise ValidationError("approved visual coverage is incomplete")
        return value

    def _approved_narration(
        self,
        topic: str,
        scene_id: str,
        revision_id: str,
    ) -> str:
        revision = self.workspace.editor.revision_store.load_revision(
            topic,
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
            revision_id,
        )
        content = revision.content
        narration = content.get("narration") if isinstance(content, dict) else None
        if not isinstance(narration, str) or not narration.strip():
            raise ValidationError(f"approved narration is empty: {scene_id}")
        viewer_text = strip_source_anchors(narration)
        if not viewer_text:
            raise ValidationError(f"approved narration is empty: {scene_id}")
        return viewer_text

    def _visual_allocations(
        self,
        topic: str,
        scene_id: str,
        script_id: str,
        approved_slots: tuple[dict[str, Any], ...],
        scene_start: float,
        scene_end: float,
        request: RenderRequest,
    ) -> tuple[VisualAllocation, ...]:
        revisions: list[tuple[str, Any]] = []
        for slot in approved_slots:
            revision_id = slot["approved_revision_id"]
            revision = self.visual_store.load_asset(topic, revision_id)
            if revision.scene_id != scene_id:
                raise ValidationError("visual revision belongs to another scene")
            if revision.scene_script_revision_id != script_id:
                raise ValidationError(f"visual is stale for scene script: {scene_id}")
            report = self.visual_store.load_validation(topic, revision_id)
            if report is None or not report.valid:
                raise ValidationError(f"visual validation is missing: {scene_id}")
            revisions.append((slot["slot_kind"], revision))
        if not revisions:
            if not request.placeholder_mode:
                raise ValidationError(f"approved visual is missing: {scene_id}")
            return (
                VisualAllocation(
                    slot_kind="primary",
                    media_type="placeholder",
                    asset_revision_id=None,
                    content_sha256=_PLACEHOLDER_SHA256,
                    source_path=None,
                    start_sec=scene_start,
                    end_sec=scene_end,
                    duration_sec=round(scene_end - scene_start, 4),
                    effect="static",
                ),
            )
        duration = scene_end - scene_start
        part = duration / len(revisions)
        allocations: list[VisualAllocation] = []
        cursor = scene_start
        for index, (slot_kind, revision) in enumerate(revisions):
            end = scene_end if index == len(revisions) - 1 else round(cursor + part, 4)
            allocations.append(
                VisualAllocation(
                    slot_kind=slot_kind,
                    media_type=revision.media_type,
                    asset_revision_id=revision.asset_revision_id,
                    content_sha256=revision.content_sha256,
                    source_path=str(self.visual_store.asset_path(topic, revision)),
                    start_sec=round(cursor, 4),
                    end_sec=round(end, 4),
                    duration_sec=round(end - cursor, 4),
                    effect=(
                        request.motion_preset
                        if revision.media_type == "image"
                        else "static"
                    ),
                )
            )
            cursor = end
        return tuple(allocations)

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00",
            "Z",
        )


def _unique_by_scene(value: Any, label: str) -> dict[str, dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ValidationError(f"{label} must contain scene segments")
    result: dict[str, dict[str, Any]] = {}
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("scene_id"), str):
            raise ValidationError(f"{label} contains an invalid scene segment")
        scene_id = item["scene_id"]
        if scene_id in result:
            raise ValidationError(f"{label} scene IDs must be unique")
        result[scene_id] = item
    return result


def _approved_visual_slots(
    manifest: dict[str, Any],
) -> dict[str, tuple[dict[str, Any], ...]]:
    raw = manifest.get("slots", [])
    if not isinstance(raw, list):
        raise ValidationError("visual manifest slots must be a list")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in raw:
        if not isinstance(item, dict):
            raise ValidationError("visual manifest contains an invalid slot")
        scene_id = item.get("scene_id")
        slot_kind = item.get("slot_kind")
        approved_id = item.get("approved_revision_id")
        if not all(isinstance(value, str) for value in (scene_id, slot_kind)):
            raise ValidationError("visual manifest slot identity is invalid")
        if approved_id is None:
            continue
        if not isinstance(approved_id, str):
            raise ValidationError("visual manifest approved revision is invalid")
        grouped.setdefault(scene_id, []).append(item)
    return {
        scene_id: tuple(
            sorted(items, key=lambda item: _SLOT_ORDER.get(item["slot_kind"], 99))
        )
        for scene_id, items in grouped.items()
    }


def _subtitle_segment(
    sequence: int,
    scene_id: str,
    text: str,
    scene_start: float,
    scene_end: float,
    alignment: dict[str, Any] | None,
) -> SubtitleSegment:
    start = scene_start
    end = scene_end
    source = "scene_duration"
    if isinstance(alignment, dict):
        starts = alignment.get("character_start_times_seconds")
        ends = alignment.get("character_end_times_seconds")
        if (
            isinstance(starts, list)
            and isinstance(ends, list)
            and starts
            and ends
            and isinstance(starts[0], (int, float))
            and not isinstance(starts[0], bool)
            and isinstance(ends[-1], (int, float))
            and not isinstance(ends[-1], bool)
        ):
            aligned_start = max(scene_start, scene_start + float(starts[0]))
            aligned_end = min(scene_end, scene_start + float(ends[-1]))
            if aligned_end > aligned_start:
                start, end, source = aligned_start, aligned_end, "provider_alignment"
    return SubtitleSegment(
        sequence=sequence,
        scene_id=scene_id,
        start_sec=round(start, 4),
        end_sec=round(end, 4),
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        timing_source=source,
    )


def _positive_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{label} must be a number")
    result = float(value)
    if result <= 0:
        raise ValidationError(f"{label} must be positive")
    return result
