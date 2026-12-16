"""Coordinate visual generation, selection and review across scene revisions."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from uuid import uuid4

from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.application.topic.validation import resolve_topic_path
from core.application.visuals.visual_store import VisualStore
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.thumbnail_hypotheses import (
    PROMISE_REVIEW_CHECKS,
    PromiseReviewChecklistItem,
    ThumbnailHypothesisSet,
    ThumbnailPromiseReview,
)
from core.domain.visuals import (
    VISUAL_SLOT_KINDS,
    LicenseMetadata,
    SceneVisualSlot,
    ThumbnailRevision,
    VisualAssetManifest,
    VisualAssetRevision,
    VisualPromptRevision,
    VisualValidationReport,
)
from core.infrastructure.storage.paths import ensure_within_root
from core.infrastructure.storage.thumbnail_promise_review_store import (
    ThumbnailPromiseReviewStore,
)
from core.production.content.editorial_rubric import strip_source_anchors
from core.production.visuals.visual_event_planner import (
    plan_visual_events,
    unavailable_visual_event_plan,
)
from core.production.visuals.providers import (
    VisualProvider,
    create_visual_provider,
)
from core.production.visuals.thumbnail_hypothesis_planner import (
    build_thumbnail_hypotheses,
    unavailable_thumbnail_hypotheses,
)
from core.production.visuals.visual_processor import (
    VISUAL_VALIDATOR_VERSION,
    VisualInspection,
    VisualProcessor,
)
from core.production.video.tool_resolver import MediaToolResolver
from exceptions.validation import ValidationError


Clock = Callable[[], datetime]
IdFactory = Callable[[str], str]
ProviderFactory = Callable[[str], VisualProvider]
PROMPT_FIELDS = frozenset(
    {
        "description",
        "composition",
        "style",
        "subject",
        "environment",
        "camera",
        "lighting",
        "aspect_ratio",
        "negative_prompt",
        "consistency_notes",
        "channel_preset",
        "provider",
        "model",
        "seed",
    }
)


class VisualWorkflowService:
    """Coordinate editable prompts, visual slots, approval, and manifests."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        workspace_service: TopicWorkspaceService | None = None,
        store: VisualStore | None = None,
        promise_review_store: ThumbnailPromiseReviewStore | None = None,
        processor: VisualProcessor | None = None,
        provider_factory: ProviderFactory | None = None,
        clock: Clock | None = None,
        id_factory: IdFactory | None = None,
    ) -> None:
        self.workspace = workspace_service or TopicWorkspaceService(
            data_dir=data_dir,
            output_dir=output_dir,
        )
        self.data_dir = self.workspace.data_dir
        self.output_dir = self.workspace.output_dir
        self.store = store or VisualStore(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
        )
        self.promise_review_store = (
            promise_review_store
            or ThumbnailPromiseReviewStore(self.output_dir)
        )
        if processor is not None:
            self.processor = processor
        else:
            media_tools = MediaToolResolver().resolve()
            self.processor = VisualProcessor(
                ffprobe_path=media_tools.ffprobe_path or "ffprobe"
            )
        self._provider_factory = provider_factory or create_visual_provider
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory or _new_id

    def get_workspace(self, topic: str) -> dict[str, Any]:
        context = self._context(topic, require_approved=False)
        stored = self.store.list_workspace(topic)
        scenes = [
            self._scene_workspace(topic, scene, stored)
            for scene in context["scenes"]
        ]
        consistency = self._consistency_checks(scenes)
        return {
            "schema_version": stored["schema_version"],
            "topic": topic,
            "final_script_revision_id": context["final_id"],
            "final_script_approved": context["final_id"] is not None,
            "provider_diagnostics": {
                "provider": "mock",
                "model": "mock-visual-v1",
                "ready": True,
                "network_required": False,
                "manual_import_available": True,
                "supported_media": ["image", "video"],
                "available_providers": ["mock", "local_http", "manual"],
                "local_http_configured": bool(
                    os.getenv("TOYOUGEN_VISUAL_ENDPOINT")
                ),
            },
            "scenes": scenes,
            "coverage": self._coverage(scenes),
            "consistency": consistency,
            "visual_event_plan": self._visual_event_plan(context),
            "manifest": stored["manifest"],
            "thumbnail": self._thumbnail_workspace(topic, stored),
            "thumbnail_hypotheses": self._thumbnail_hypotheses(
                topic,
                context,
            ),
            "updated_at": stored.get("updated_at"),
        }

    def generate_prompts(
        self,
        topic: str,
        scene_ids: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        selected = self._selected_scenes(context, scene_ids)
        revisions = [
            self._save_prompt_revision(
                topic,
                scene,
                self._default_prompt(scene, context),
                created_by="visual-prompt-generator",
            )
            for scene in selected
        ]
        return {"prompts": [revision.to_dict() for revision in revisions]}

    def save_prompt(
        self,
        topic: str,
        scene_id: str,
        value: Mapping[str, Any],
        *,
        updated_by: str = "workspace",
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        scene = self._scene(context, scene_id)
        if not isinstance(value, Mapping):
            raise ValidationError("visual prompt must be an object")
        unknown = sorted(set(value) - PROMPT_FIELDS)
        if unknown:
            raise ValidationError(
                "unknown visual prompt fields: " + ", ".join(unknown)
            )
        stored = self.store.list_workspace(topic)
        existing = (
            stored["scenes"].get(scene_id, {})
            .get("prompts", {})
            .get("revisions", [])
        )
        active_id = (
            stored["scenes"].get(scene_id, {})
            .get("prompts", {})
            .get("active_revision_id")
        )
        active = next(
            (
                item
                for item in existing
                if item["prompt_revision_id"] == active_id
            ),
            None,
        )
        defaults = (
            {key: active[key] for key in PROMPT_FIELDS}
            if active is not None
            else self._default_prompt(scene, context)
        )
        merged = {**defaults, **dict(value)}
        revision = self._save_prompt_revision(
            topic,
            scene,
            merged,
            created_by=updated_by,
        )
        return {"prompt": revision.to_dict()}

    def preview_prompt(
        self,
        topic: str,
        scene_id: str,
        value: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        scene = self._scene(context, scene_id)
        payload = self._active_prompt_dict(topic, scene_id)
        if payload is None:
            payload = self._default_prompt(scene, context)
        if value is not None:
            if not isinstance(value, Mapping):
                raise ValidationError("visual prompt preview must be an object")
            unknown = sorted(set(value) - PROMPT_FIELDS)
            if unknown:
                raise ValidationError(
                    "unknown visual prompt fields: " + ", ".join(unknown)
                )
            payload = {**payload, **dict(value)}
        return {
            "scene_id": scene_id,
            "rendered_prompt": _render_prompt(payload),
            "negative_prompt": str(payload.get("negative_prompt") or ""),
            "aspect_ratio": str(payload.get("aspect_ratio") or "16:9"),
        }

    def generate(
        self,
        topic: str,
        *,
        scene_ids: Iterable[str] | None = None,
        slot_kind: str = "primary",
        mode: str = "selected",
        provider: str = "mock",
    ) -> dict[str, Any]:
        if slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        if mode not in {"selected", "missing", "regenerate"}:
            raise ValidationError(
                "visual generation mode must be selected, missing, or regenerate"
            )
        context = self._context(topic, require_approved=True)
        if mode == "missing":
            workspace = self.get_workspace(topic)
            selected_ids = {
                scene["scene_id"]
                for scene in workspace["scenes"]
                if not scene["slots"][slot_kind]["current_revision"]
            }
            selected = [
                scene
                for scene in context["scenes"]
                if scene["scene_id"] in selected_ids
            ]
        else:
            selected = self._selected_scenes(context, scene_ids)
        visual_provider = self._provider_factory(provider)
        results = []
        for scene in selected:
            prompt = self._active_prompt(topic, scene["scene_id"])
            if prompt is None:
                raise ValidationError(
                    f"visual prompt is required: {scene['scene_id']}"
                )
            if prompt.scene_script_revision_id != scene["script_id"]:
                raise ValidationError(
                    f"visual prompt is stale: {scene['scene_id']}"
                )
            response = visual_provider.generate(prompt, seed=prompt.seed)
            result = self.import_scene_asset(
                topic,
                scene["scene_id"],
                slot_kind,
                filename=response.filename,
                content=response.content,
                source_type="generated",
                provider=response.provider,
                model=response.model,
                source_url=response.source_url,
                seed=response.seed,
                prompt_revision_id=prompt.prompt_revision_id,
                license_metadata={
                    "license_name": "Locally generated mock asset",
                    "usage_notes": (
                        "Deterministic local placeholder; replace before "
                        "publication when artistic visuals are required."
                    ),
                    "commercial_use_allowed": True,
                },
            )
            results.append(result["asset"])
        return {"assets": results}

    def import_scene_asset(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        *,
        filename: str,
        content: bytes,
        license_metadata: Mapping[str, Any] | None = None,
        source_type: str = "manual",
        provider: str = "manual",
        model: str = "manual-import",
        source_url: str | None = None,
        seed: int | None = None,
        prompt_revision_id: str | None = None,
    ) -> dict[str, Any]:
        if slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        context = self._context(topic, require_approved=True)
        scene = self._scene(context, scene_id)
        license_value = LicenseMetadata.from_dict(license_metadata or {})
        known_hashes = self.store.all_content_hashes(topic)
        inspection = self.processor.inspect(
            filename,
            content,
            target_kind="asset",
            known_hashes=known_hashes,
        )
        stored = self.store.list_workspace(topic)
        selection = (
            stored["scenes"].get(scene_id, {})
            .get("slots", {})
            .get(slot_kind, {})
        )
        parent_id = selection.get("active_revision_id")
        revision_id = self._id_factory("visual")
        source_path, preview_path, _ = self.store.new_asset_paths(
            topic,
            scene_id,
            slot_kind,
            revision_id,
            filename,
        )
        root = self._visual_root(topic)
        revision = VisualAssetRevision(
            asset_revision_id=revision_id,
            topic=topic,
            scene_id=scene_id,
            slot_kind=slot_kind,
            scene_script_revision_id=scene["script_id"],
            prompt_revision_id=prompt_revision_id,
            provider=provider,
            model=model,
            source_type=source_type,
            source_url=source_url,
            original_filename=filename,
            stored_path=source_path.relative_to(root).as_posix(),
            preview_path=preview_path.relative_to(root).as_posix(),
            content_sha256=inspection.content_sha256,
            width=inspection.width,
            height=inspection.height,
            aspect_ratio=inspection.aspect_ratio,
            mime_type=inspection.mime_type,
            size_bytes=inspection.size_bytes,
            media_type=inspection.media_type,
            duration_sec=inspection.duration_sec,
            has_alpha=inspection.has_alpha,
            license=license_value,
            created_at=self._timestamp(),
            seed=seed,
            parent_asset_revision_id=parent_id,
        )
        self.store.publish_asset(
            revision,
            content,
            inspection.preview_bytes,
        )
        report = self._validation_report(
            revision.asset_revision_id,
            revision.content_sha256,
            inspection,
            license_value,
            target_kind="asset",
        )
        self.store.save_validation(topic, report)
        return {"asset": revision.to_dict(), "validation": report.to_dict()}

    def approve(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        revision_id: str | None = None,
        *,
        approved_by: str = "workspace",
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        scene = self._scene(context, scene_id)
        stored = self.store.list_workspace(topic)
        selection = (
            stored["scenes"].get(scene_id, {})
            .get("slots", {})
            .get(slot_kind, {})
        )
        selected_id = revision_id or selection.get("active_revision_id")
        if not isinstance(selected_id, str):
            raise ValidationError("visual slot has no active revision")
        revision = self.store.load_asset(topic, selected_id)
        if revision.scene_script_revision_id != scene["script_id"]:
            raise ValidationError("stale visual revision cannot be approved")
        approval = self.store.approve_asset(
            topic,
            scene_id,
            slot_kind,
            selected_id,
            approved_at=self._timestamp(),
            approved_by=approved_by,
        )
        return {"approval": approval}

    def detach(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        *,
        confirm_approved: bool = False,
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=False)
        self._scene(context, scene_id)
        return self.store.detach_slot(
            topic,
            scene_id,
            slot_kind,
            confirm_approved=confirm_approved,
        )

    def build_manifest(self, topic: str) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        workspace = self.get_workspace(topic)
        slots: list[SceneVisualSlot] = []
        assets: list[dict[str, Any]] = []
        missing: list[str] = []
        for scene in workspace["scenes"]:
            for slot_kind, value in scene["slots"].items():
                selection = value["selection"]
                approved_id = selection.get("approved_revision_id")
                required = bool(value["required"])
                if required and not approved_id:
                    missing.append(f"{scene['scene_id']}:{slot_kind}")
                slot = SceneVisualSlot(
                    scene_id=scene["scene_id"],
                    slot_kind=slot_kind,
                    required=required,
                    revision_ids=tuple(selection.get("revision_ids", [])),
                    active_revision_id=selection.get("active_revision_id"),
                    approved_revision_id=approved_id,
                    approval_state=("approved" if approved_id else "draft"),
                    approved_at=(selection.get("approval") or {}).get(
                        "approved_at"
                    ),
                    approved_by=(selection.get("approval") or {}).get(
                        "approved_by"
                    ),
                )
                slots.append(slot)
                if approved_id:
                    revision = self.store.load_asset(topic, approved_id)
                    if revision.scene_script_revision_id != scene["script_id"]:
                        missing.append(f"{scene['scene_id']}:{slot_kind}:stale")
                    assets.append(revision.to_dict())
        if missing:
            raise ValidationError(
                "approved visual coverage is incomplete: " + ", ".join(missing)
            )
        thumbnail_id = workspace["thumbnail"].get("approved_revision_id")
        manifest = VisualAssetManifest(
            manifest_id=self._id_factory("visual_manifest"),
            topic=topic,
            final_script_revision_id=context["final_id"],
            slots=tuple(slots),
            assets=tuple(assets),
            thumbnail_revision_id=thumbnail_id,
            coverage_ready=True,
            created_at=self._timestamp(),
        )
        self.store.save_manifest(manifest)
        return manifest.to_dict()

    def import_thumbnail(
        self,
        topic: str,
        *,
        filename: str,
        content: bytes,
        prompt: str = "",
        title_safe_area: Mapping[str, Any] | None = None,
        license_metadata: Mapping[str, Any] | None = None,
        source_type: str = "manual",
        provider: str = "manual",
        model: str = "manual-import",
        source_url: str | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        self._context(topic, require_approved=True)
        if not isinstance(prompt, str):
            raise ValidationError("thumbnail prompt must be a string")
        license_value = LicenseMetadata.from_dict(license_metadata or {})
        inspection = self.processor.inspect(
            filename,
            content,
            target_kind="thumbnail",
            known_hashes=self.store.all_content_hashes(topic),
        )
        stored = self.store.list_workspace(topic)
        parent_id = stored["thumbnail"].get("active_revision_id")
        revision_id = self._id_factory("thumbnail")
        source_path, preview_path, _ = self.store.new_thumbnail_paths(
            topic,
            revision_id,
            filename,
        )
        root = self._visual_root(topic)
        safe_area = dict(
            title_safe_area
            or {"left": 0.08, "top": 0.08, "right": 0.92, "bottom": 0.92}
        )
        revision = ThumbnailRevision(
            thumbnail_revision_id=revision_id,
            topic=topic,
            prompt=prompt.strip(),
            provider=provider,
            model=model,
            source_type=source_type,
            source_url=source_url,
            original_filename=filename,
            stored_path=source_path.relative_to(root).as_posix(),
            preview_path=preview_path.relative_to(root).as_posix(),
            content_sha256=inspection.content_sha256,
            width=inspection.width,
            height=inspection.height,
            aspect_ratio=inspection.aspect_ratio,
            mime_type=inspection.mime_type,
            size_bytes=inspection.size_bytes,
            title_safe_area=safe_area,
            license=license_value,
            created_at=self._timestamp(),
            seed=seed,
            parent_thumbnail_revision_id=parent_id,
        )
        self.store.publish_thumbnail(
            revision,
            content,
            inspection.preview_bytes,
        )
        report = self._validation_report(
            revision.thumbnail_revision_id,
            revision.content_sha256,
            inspection,
            license_value,
            target_kind="thumbnail",
        )
        self.store.save_validation(topic, report)
        return {
            "thumbnail": revision.to_dict(),
            "validation": report.to_dict(),
        }

    def generate_thumbnail(
        self,
        topic: str,
        *,
        prompt: str,
        provider: str = "mock",
        seed: int | None = None,
        title_safe_area: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValidationError("thumbnail prompt must be non-empty")
        prompt_revision = VisualPromptRevision(
            prompt_revision_id=self._id_factory("thumbnail_prompt"),
            topic=topic,
            scene_id="thumbnail",
            scene_script_revision_id=context["final_id"],
            description=prompt.strip(),
            composition="High-impact 16:9 thumbnail with title-safe negative space",
            style=context["style"],
            subject=prompt.strip(),
            environment="Clean editorial background",
            camera="Bold close or medium framing",
            lighting="High contrast, readable at small sizes",
            aspect_ratio="16:9",
            negative_prompt="watermarks, logos, small unreadable text",
            consistency_notes="Match the channel visual preset.",
            channel_preset=context["style"],
            provider=provider,
            model="mock-visual-v1",
            created_at=self._timestamp(),
            created_by="thumbnail-generator",
            seed=seed,
        )
        response = self._provider_factory(provider).generate(
            prompt_revision,
            seed=seed,
        )
        return self.import_thumbnail(
            topic,
            filename=response.filename,
            content=response.content,
            prompt=prompt,
            title_safe_area=title_safe_area,
            source_type="generated",
            provider=response.provider,
            model=response.model,
            source_url=response.source_url,
            seed=response.seed,
            license_metadata={
                "license_name": "Locally generated mock thumbnail",
                "usage_notes": (
                    "Deterministic local placeholder; review before publication."
                ),
                "commercial_use_allowed": True,
            },
        )

    def approve_thumbnail(
        self,
        topic: str,
        revision_id: str | None = None,
        *,
        approved_by: str = "workspace",
    ) -> dict[str, Any]:
        self._context(topic, require_approved=True)
        stored = self.store.list_workspace(topic)
        selected_id = revision_id or stored["thumbnail"].get(
            "active_revision_id"
        )
        if not isinstance(selected_id, str):
            raise ValidationError("thumbnail has no active revision")
        approval = self.store.approve_thumbnail(
            topic,
            selected_id,
            approved_at=self._timestamp(),
            approved_by=approved_by,
        )
        return {"approval": approval}

    def save_thumbnail_promise_review(
        self,
        topic: str,
        *,
        set_sha256: str,
        selected_hypothesis_id: str,
        operator_id: str,
        decision: str,
        notes: str,
        checklist: list[dict[str, Any]],
    ) -> ThumbnailPromiseReview:
        context = self._context(topic, require_approved=True)
        hypotheses = self._current_thumbnail_hypotheses(context)
        if hypotheses.set_sha256 != set_sha256:
            raise ValidationError(
                "thumbnail promise review does not match the current hypotheses"
            )
        if selected_hypothesis_id not in {
            item.hypothesis_id for item in hypotheses.hypotheses
        }:
            raise ValidationError("selected thumbnail hypothesis is invalid")
        if not isinstance(checklist, list) or not all(
            isinstance(item, dict) for item in checklist
        ):
            raise ValidationError("promise review checklist must be a list of objects")
        parsed = tuple(
            PromiseReviewChecklistItem.from_dict(item) for item in checklist
        )
        if tuple(item.check_id for item in parsed) != PROMISE_REVIEW_CHECKS:
            raise ValidationError(
                "promise review checklist does not match the current contract"
            )
        review = ThumbnailPromiseReview(
            review_id=self._id_factory("promise_review"),
            topic=topic,
            final_script_revision_id=hypotheses.final_script_revision_id,
            outline_revision_id=hypotheses.outline_revision_id,
            set_sha256=hypotheses.set_sha256,
            selected_hypothesis_id=selected_hypothesis_id,
            operator_id=operator_id,
            decision=decision,
            notes=notes,
            created_at=self._timestamp(),
            checklist=parsed,
        )
        self.promise_review_store.save(review)
        return review

    def thumbnail_content(
        self,
        topic: str,
        revision_id: str,
        *,
        preview: bool = False,
    ) -> tuple[bytes, str]:
        revision = self.store.load_thumbnail(topic, revision_id)
        if preview:
            return (
                self.store.thumbnail_preview_path(topic, revision).read_bytes(),
                "image/png",
            )
        return (
            self.store.thumbnail_path(topic, revision).read_bytes(),
            revision.mime_type,
        )

    def asset_content(
        self,
        topic: str,
        revision_id: str,
        *,
        preview: bool = False,
    ) -> tuple[bytes, str]:
        revision = self.store.load_asset(topic, revision_id)
        if preview:
            return self.store.asset_preview_path(topic, revision).read_bytes(), "image/png"
        return self.store.asset_path(topic, revision).read_bytes(), revision.mime_type

    def _scene_workspace(
        self,
        topic: str,
        scene: dict[str, Any],
        stored: dict[str, Any],
    ) -> dict[str, Any]:
        stored_scene = stored["scenes"].get(scene["scene_id"], {})
        prompt_selection = stored_scene.get(
            "prompts",
            {"revision_ids": [], "active_revision_id": None, "revisions": []},
        )
        active_prompt = next(
            (
                item
                for item in prompt_selection.get("revisions", [])
                if item["prompt_revision_id"]
                == prompt_selection.get("active_revision_id")
            ),
            None,
        )
        prompt_stale = bool(
            active_prompt
            and active_prompt["scene_script_revision_id"] != scene["script_id"]
        )
        slots: dict[str, Any] = {}
        for slot_kind in sorted(VISUAL_SLOT_KINDS):
            selection = stored_scene.get("slots", {}).get(
                slot_kind,
                {
                    "revision_ids": [],
                    "active_revision_id": None,
                    "approved_revision_id": None,
                    "approval": None,
                    "revisions": [],
                },
            )
            current_id = (
                selection.get("active_revision_id")
                or selection.get("approved_revision_id")
            )
            current = next(
                (
                    item
                    for item in selection.get("revisions", [])
                    if item["asset_revision_id"] == current_id
                ),
                None,
            )
            report = (
                self.store.load_validation(topic, current_id)
                if isinstance(current_id, str)
                else None
            )
            stale = bool(
                current
                and current["scene_script_revision_id"] != scene["script_id"]
            )
            approved_id = selection.get("approved_revision_id")
            approved_ready = isinstance(approved_id, str)
            if approved_ready:
                approved = self.store.load_asset(topic, approved_id)
                approved_report = self.store.load_validation(topic, approved_id)
                approved_ready = bool(
                    approved.scene_script_revision_id == scene["script_id"]
                    and approved_report is not None
                    and approved_report.valid
                )
            slots[slot_kind] = {
                "slot_kind": slot_kind,
                "required": slot_kind == "primary",
                "selection": selection,
                "current_revision": current,
                "validation": report.to_dict() if report else None,
                "stale": stale,
                "approval_state": (
                    "approved"
                    if current_id and current_id == approved_id
                    else "draft"
                ),
                "coverage_ready": approved_ready,
            }
        return {
            **scene,
            "prompt_selection": prompt_selection,
            "active_prompt": active_prompt,
            "prompt_stale": prompt_stale,
            "prompt_preview": (
                _render_prompt(active_prompt) if active_prompt else None
            ),
            "slots": slots,
        }

    def _thumbnail_workspace(
        self,
        topic: str,
        stored: dict[str, Any],
    ) -> dict[str, Any]:
        selection = stored["thumbnail"]
        current_id = (
            selection.get("active_revision_id")
            or selection.get("approved_revision_id")
        )
        current = next(
            (
                item
                for item in selection.get("revisions", [])
                if item["thumbnail_revision_id"] == current_id
            ),
            None,
        )
        report = (
            self.store.load_validation(topic, current_id)
            if isinstance(current_id, str)
            else None
        )
        return {
            **selection,
            "current_revision": current,
            "validation": report.to_dict() if report else None,
            "approval_state": (
                "approved"
                if current_id
                and current_id == selection.get("approved_revision_id")
                else "draft"
            ),
        }

    def _coverage(self, scenes: list[dict[str, Any]]) -> dict[str, Any]:
        missing = [
            {
                "scene_id": scene["scene_id"],
                "slot_kind": slot_kind,
            }
            for scene in scenes
            for slot_kind, slot in scene["slots"].items()
            if slot["required"] and not slot["coverage_ready"]
        ]
        return {
            "ready": bool(scenes) and not missing,
            "active_scene_count": len(scenes),
            "covered_scene_count": sum(
                1
                for scene in scenes
                if scene["slots"]["primary"]["coverage_ready"]
            ),
            "missing": missing,
        }

    @staticmethod
    def _visual_event_plan(context: dict[str, Any]) -> dict[str, Any]:
        final_id = context.get("final_id")
        scene_plan_id = context.get("scene_plan_id")
        if not isinstance(final_id, str):
            return unavailable_visual_event_plan(
                "Approve the final script before visual event planning."
            )
        if not isinstance(scene_plan_id, str):
            return unavailable_visual_event_plan(
                "Approve a beat-level scene plan before visual event planning."
            )
        try:
            plan = plan_visual_events(
                topic=context["topic"],
                final_script_revision_id=final_id,
                scene_plan_revision_id=scene_plan_id,
                scenes=context["scenes"],
            )
        except ValidationError as exc:
            return unavailable_visual_event_plan(str(exc))
        return {"available": True, **plan.to_dict()}

    def _thumbnail_hypotheses(
        self,
        topic: str,
        context: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            hypotheses = self._current_thumbnail_hypotheses(context)
        except ValidationError as exc:
            return unavailable_thumbnail_hypotheses(str(exc))
        reviews = self.promise_review_store.list(topic)
        current = [
            review
            for review in reviews
            if review.set_sha256 == hypotheses.set_sha256
        ]
        latest = current[-1] if current else reviews[-1] if reviews else None
        return {
            "available": True,
            **hypotheses.to_dict(),
            "promise_review": {
                "available": latest is not None,
                "stale": latest is not None and not bool(current),
                "review": latest.to_dict() if latest is not None else None,
            },
        }

    @staticmethod
    def _current_thumbnail_hypotheses(
        context: dict[str, Any],
    ) -> ThumbnailHypothesisSet:
        final_id = context.get("final_id")
        outline_id = context.get("outline_revision_id")
        story_plan = context.get("story_plan")
        if not isinstance(final_id, str):
            raise ValidationError(
                "Approve the final script before packaging review."
            )
        if not isinstance(outline_id, str) or not isinstance(story_plan, dict):
            raise ValidationError(
                "Approve an outline with StoryPlan before packaging review."
            )
        return build_thumbnail_hypotheses(
            topic=context["topic"],
            final_script_revision_id=final_id,
            outline_revision_id=outline_id,
            story_plan=story_plan,
        )

    def _consistency_checks(
        self,
        scenes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        current_assets = [
            slot["current_revision"]
            for scene in scenes
            for slot in scene["slots"].values()
            if slot["current_revision"] is not None
        ]
        hashes = [item["content_sha256"] for item in current_assets]
        ratios = {item["aspect_ratio"] for item in current_assets}
        prompt_previews = [
            scene["prompt_preview"]
            for scene in scenes
            if scene["prompt_preview"]
        ]
        styles = {
            scene["active_prompt"]["style"].strip().casefold()
            for scene in scenes
            if scene["active_prompt"]
            and scene["active_prompt"]["style"].strip()
        }
        missing_license = sum(
            1
            for item in current_assets
            if not LicenseMetadata.from_dict(item["license"]).is_documented
        )
        low_resolution = sum(
            1
            for item in current_assets
            if item["width"] < 1280 or item["height"] < 720
        )
        return [
            _check(
                "aspect_ratio",
                len(ratios) <= 1,
                "Current assets use inconsistent aspect ratios",
            ),
            _check(
                "duplicate_visual",
                len(hashes) == len(set(hashes)),
                "Duplicate visual content is active",
            ),
            _check(
                "repeated_prompt",
                len(prompt_previews) == len(set(prompt_previews)),
                "The same rendered prompt is repeated across scenes",
            ),
            _check(
                "low_resolution",
                low_resolution == 0,
                f"{low_resolution} active visual(s) are below 1280x720",
            ),
            _check(
                "license_metadata",
                missing_license == 0,
                f"{missing_license} active visual(s) lack license notes",
            ),
            {
                **_check(
                    "style_consistency",
                    len(styles) <= 1,
                    "Prompt styles differ across active scenes",
                ),
                "method": "heuristic",
                "note": "This check compares prompt labels, not artistic quality.",
            },
        ]

    def _validation_report(
        self,
        revision_id: str,
        content_sha256: str,
        inspection: VisualInspection,
        license_value: LicenseMetadata,
        *,
        target_kind: str,
    ) -> VisualValidationReport:
        warnings = list(inspection.warnings)
        if not license_value.is_documented:
            warnings.append("license metadata is missing")
        status = "warning" if warnings else "passed"
        return VisualValidationReport(
            target_revision_id=revision_id,
            target_kind=target_kind,
            content_sha256=content_sha256,
            status=status,
            valid=True,
            errors=(),
            warnings=tuple(dict.fromkeys(warnings)),
            metrics=inspection.metrics,
            validator_version=VISUAL_VALIDATOR_VERSION,
            created_at=self._timestamp(),
        )

    def _save_prompt_revision(
        self,
        topic: str,
        scene: dict[str, Any],
        payload: Mapping[str, Any],
        *,
        created_by: str,
    ) -> VisualPromptRevision:
        if scene["script_id"] is None:
            raise ValidationError(
                f"approved scene script is required: {scene['scene_id']}"
            )
        active = self._active_prompt(topic, scene["scene_id"])
        seed = payload.get("seed")
        if seed is not None and (
            isinstance(seed, bool) or not isinstance(seed, int)
        ):
            raise ValidationError("visual prompt seed must be an integer or null")
        revision = VisualPromptRevision(
            prompt_revision_id=self._id_factory("visual_prompt"),
            topic=topic,
            scene_id=scene["scene_id"],
            scene_script_revision_id=scene["script_id"],
            description=_string(payload, "description", required=True),
            composition=_string(payload, "composition"),
            style=_string(payload, "style"),
            subject=_string(payload, "subject"),
            environment=_string(payload, "environment"),
            camera=_string(payload, "camera"),
            lighting=_string(payload, "lighting"),
            aspect_ratio=_string(
                payload,
                "aspect_ratio",
                required=True,
            ),
            negative_prompt=_string(payload, "negative_prompt"),
            consistency_notes=_string(payload, "consistency_notes"),
            channel_preset=_string(
                payload,
                "channel_preset",
                required=True,
            ),
            provider=_string(payload, "provider", required=True),
            model=_string(payload, "model", required=True),
            created_at=self._timestamp(),
            created_by=created_by,
            parent_prompt_revision_id=(
                active.prompt_revision_id if active else None
            ),
            seed=seed,
        )
        self.store.publish_prompt(revision)
        return revision

    def _default_prompt(
        self,
        scene: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        text = scene.get("text") or scene["title"]
        description = scene.get("visual_summary") or (
            f"A clear editorial visual for {scene['title']}. "
            f"Narrative context: {text[:500]}"
        )
        return {
            "description": description,
            "composition": "Single clear focal point with title-safe negative space",
            "style": context["style"],
            "subject": scene["title"],
            "environment": "Contextually accurate documentary environment",
            "camera": "Medium-wide cinematic framing",
            "lighting": "Natural motivated lighting with readable contrast",
            "aspect_ratio": "16:9",
            "negative_prompt": (
                "watermarks, logos, unreadable text, distorted anatomy, "
                "unsafe content"
            ),
            "consistency_notes": (
                f"Keep the {context['style']} channel look consistent."
            ),
            "channel_preset": context["style"],
            "provider": "mock",
            "model": "mock-visual-v1",
            "seed": None,
        }

    def _active_prompt(
        self,
        topic: str,
        scene_id: str,
    ) -> VisualPromptRevision | None:
        stored = self.store.list_workspace(topic)
        selection = stored["scenes"].get(scene_id, {}).get("prompts", {})
        revision_id = selection.get("active_revision_id")
        if not isinstance(revision_id, str):
            return None
        return self.store.load_prompt(topic, revision_id)

    def _active_prompt_dict(
        self,
        topic: str,
        scene_id: str,
    ) -> dict[str, Any] | None:
        revision = self._active_prompt(topic, scene_id)
        if revision is None:
            return None
        value = revision.to_dict()
        return {key: value[key] for key in PROMPT_FIELDS}

    def _context(
        self,
        topic: str,
        *,
        require_approved: bool,
    ) -> dict[str, Any]:
        workspace = self.workspace.get_workspace(topic)
        final_id = workspace.final_script.summary.approved_revision_id
        outline = getattr(workspace, "outline", None)
        outline_summary = getattr(outline, "summary", None)
        outline_id = getattr(outline_summary, "approved_revision_id", None)
        story_plan: dict[str, Any] | None = None
        if isinstance(outline_id, str):
            outline_revision = self.workspace.editor.revision_store.load_revision(
                topic,
                ArtifactRef(ArtifactKind.OUTLINE),
                outline_id,
            )
            if isinstance(outline_revision.content, dict) and isinstance(
                outline_revision.content.get("story_plan"),
                dict,
            ):
                story_plan = dict(outline_revision.content["story_plan"])
        scene_plan_summary = getattr(workspace.scenes, "scene_plan_summary", None)
        scene_plan_id = getattr(
            scene_plan_summary,
            "approved_revision_id",
            None,
        )
        if require_approved and final_id is None:
            raise ValidationError(
                "approved final script is required before visual production"
            )
        script_by_id = {
            script.scene_id: script for script in workspace.scene_scripts
        }
        scenes: list[dict[str, Any]] = []
        for scene in workspace.scenes.scenes:
            script = script_by_id[scene.scene_id]
            script_id = script.summary.approved_revision_id
            narration: str | None = None
            if script_id:
                revision = self.workspace.editor.revision_store.load_revision(
                    topic,
                    ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene.scene_id),
                    script_id,
                )
                if isinstance(revision.content, dict):
                    candidate = revision.content.get("narration")
                    if isinstance(candidate, str) and candidate.strip():
                        viewer_text = strip_source_anchors(candidate)
                        if viewer_text:
                            narration = viewer_text
            if require_approved and (script_id is None or narration is None):
                raise ValidationError(
                    f"approved scene script is required: {scene.scene_id}"
                )
            value = scene.scene or {}
            scenes.append(
                {
                    "scene_id": scene.scene_id,
                    "title": value.get("title") or scene.scene_id,
                    "script_id": script_id,
                    "text": narration,
                    "visual_summary": value.get("visual_summary") or "",
                    "mood": value.get("mood") or "",
                    "image_count": value.get("image_count") or 1,
                    "duration_sec_estimate": value.get(
                        "duration_sec_estimate"
                    ),
                    "beats": value.get("beats") or [],
                }
            )
        config = load_generation_config(resolve_topic_path(self.data_dir, topic))
        return {
            "topic": topic,
            "final_id": final_id,
            "outline_revision_id": outline_id,
            "story_plan": story_plan,
            "scene_plan_id": scene_plan_id,
            "style": config.script.style,
            "scenes": scenes,
        }

    @staticmethod
    def _selected_scenes(
        context: dict[str, Any],
        scene_ids: Iterable[str] | None,
    ) -> list[dict[str, Any]]:
        requested = set(scene_ids or ())
        known = {item["scene_id"] for item in context["scenes"]}
        unknown = sorted(requested - known)
        if unknown:
            raise ValidationError(
                "unknown visual scene IDs: " + ", ".join(unknown)
            )
        if scene_ids is not None and not requested:
            raise ValidationError("scene_ids must select at least one scene")
        return [
            item
            for item in context["scenes"]
            if scene_ids is None or item["scene_id"] in requested
        ]

    @staticmethod
    def _scene(
        context: dict[str, Any],
        scene_id: str,
    ) -> dict[str, Any]:
        try:
            return next(
                item
                for item in context["scenes"]
                if item["scene_id"] == scene_id
            )
        except StopIteration as exc:
            raise ValidationError(f"active scene not found: {scene_id}") from exc

    def _visual_root(self, topic: str) -> Path:
        output_root = resolve_topic_path(self.output_dir, topic)
        return ensure_within_root(
            output_root / "text_factory" / "visuals",
            output_root,
        )

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        )


def _render_prompt(value: Mapping[str, Any]) -> str:
    fields = (
        ("Scene", "description"),
        ("Subject", "subject"),
        ("Environment", "environment"),
        ("Composition", "composition"),
        ("Camera", "camera"),
        ("Lighting", "lighting"),
        ("Style", "style"),
        ("Consistency", "consistency_notes"),
        ("Aspect ratio", "aspect_ratio"),
    )
    return "; ".join(
        f"{label}: {str(value.get(key) or '').strip()}"
        for label, key in fields
        if str(value.get(key) or "").strip()
    )


def _string(
    value: Mapping[str, Any],
    field: str,
    *,
    required: bool = False,
) -> str:
    raw = value.get(field, "")
    if not isinstance(raw, str):
        raise ValidationError(f"visual prompt {field} must be a string")
    if required and not raw.strip():
        raise ValidationError(
            f"visual prompt {field} must be a non-empty string"
        )
    return raw.strip()


def _check(key: str, passed: bool, warning: str) -> dict[str, Any]:
    return {
        "key": key,
        "status": "passed" if passed else "warning",
        "warning": None if passed else warning,
    }


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"
