"""Coordinate narration generation, review and reuse across scene revisions."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from uuid import uuid4

from core.application.audio.audio_store import AudioStore
from core.application.config.generation_config_loader import (
    load_generation_config,
)
from core.application.operator.settings_service import OperatorSettingsService
from core.application.topic.validation import resolve_topic_path
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.audio import (
    AudioGenerationRequest,
    AudioManifest,
    AudioRevision,
    AudioSegment,
    AudioValidationReport,
    PronunciationEntry,
    VoiceProfile,
)
from core.infrastructure.storage.atomic import atomic_write_bytes
from core.production.audio.audio_processor import (
    AUDIO_VALIDATOR_VERSION,
    AudioProcessor,
    AudioProbe,
)
from core.production.audio.providers.base import (
    AudioProvider,
    AudioProviderResponse,
)
from core.production.audio.providers.factory import create_audio_provider
from core.production.content.editorial_rubric import strip_source_anchors
from core.production.video.tool_resolver import MediaToolResolver
from exceptions.validation import ValidationError


ProviderFactory = Callable[..., AudioProvider]
Clock = Callable[[], datetime]
IdFactory = Callable[[str], str]


class AudioWorkflowService:
    """Coordinate versioned scene narration without mutating prior audio."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        workspace_service: TopicWorkspaceService | None = None,
        store: AudioStore | None = None,
        processor: AudioProcessor | None = None,
        operator_settings: OperatorSettingsService | None = None,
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
        self.store = store or AudioStore(
            data_dir=self.data_dir,
            output_dir=self.output_dir,
        )
        self.operator_settings = operator_settings or OperatorSettingsService(
            base_dir=self.data_dir.parent,
        )
        settings = self.operator_settings.get_settings()["settings"]
        if processor is not None:
            self.processor = processor
        else:
            media_tools = MediaToolResolver(
                explicit_ffmpeg=settings["ffmpeg_path"],
                explicit_ffprobe=settings.get("ffprobe_path", "ffprobe"),
            ).resolve()
            self.processor = AudioProcessor(
                ffmpeg_path=(media_tools.ffmpeg_path or settings["ffmpeg_path"])
            )
        self._provider_factory = provider_factory or create_audio_provider
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory or _new_id

    def get_workspace(self, topic: str) -> dict[str, Any]:
        context = self._context(topic, require_approved=False)
        stored = self.store.list_workspace(topic)
        scenes: list[dict[str, Any]] = []
        for item in context["scenes"]:
            scene_id = item["scene_id"]
            selection = stored["scenes"].get(
                scene_id,
                {
                    "revision_ids": [],
                    "generated_revision_id": None,
                    "draft_revision_id": None,
                    "approved_revision_id": None,
                    "approval": None,
                    "revisions": [],
                },
            )
            current_id = (
                selection.get("draft_revision_id")
                or selection.get("approved_revision_id")
            )
            current = next(
                (
                    revision
                    for revision in selection.get("revisions", [])
                    if revision["audio_revision_id"] == current_id
                ),
                None,
            )
            validation = (
                self.store.load_validation(topic, current_id).to_dict()
                if current_id
                and self.store.load_validation(topic, current_id) is not None
                else None
            )
            stale_reasons: list[str] = []
            if current is not None:
                if current["final_script_revision_id"] != context["final_id"]:
                    stale_reasons.append("approved final script changed")
                if current["scene_script_revision_id"] != item["script_id"]:
                    stale_reasons.append("approved scene script changed")
            scenes.append(
                {
                    **item,
                    "selection": selection,
                    "current_revision": current,
                    "validation": validation,
                    "stale": bool(stale_reasons),
                    "stale_reasons": stale_reasons,
                }
            )
        return {
            **stored,
            "profile": context["profile"].to_dict(),
            "final_script_revision_id": context["final_id"],
            "final_script_approved": context["final_id"] is not None,
            "scenes": scenes,
            "provider_diagnostics": self.provider_diagnostics(topic),
        }

    def provider_diagnostics(self, topic: str) -> dict[str, Any]:
        profile = self._profile(topic)
        secret = self.operator_settings.reveal_secret("tts_api_key")
        requires_secret = profile.provider == "elevenlabs"
        return {
            "provider": profile.provider,
            "model": profile.model,
            "voice": profile.voice_id,
            "ready": profile.provider != "manual" and (
                not requires_secret or bool(secret)
            ),
            "manual_import_available": True,
            "requires_api_key": requires_secret,
            "api_key_configured": bool(secret) if requires_secret else None,
            "endpoint": (
                "https://api.elevenlabs.io/v1"
                if profile.provider == "elevenlabs"
                else None
            ),
        }

    def save_pronunciation(
        self,
        topic: str,
        entries: Iterable[dict[str, Any]],
    ) -> dict[str, Any]:
        parsed = tuple(PronunciationEntry.from_dict(item) for item in entries)
        saved = self.store.save_pronunciation(
            topic,
            parsed,
            updated_at=self._timestamp(),
        )
        return {"entries": [item.to_dict() for item in saved]}

    def pronunciation_preview(self, topic: str, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ValidationError("preview text must be non-empty")
        effective, entry_ids = _apply_pronunciation(
            text,
            self.store.list_pronunciation(topic),
            provider=self._profile(topic).provider,
        )
        return {
            "text": text,
            "effective_text": effective,
            "pronunciation_entry_ids": list(entry_ids),
        }

    def generate(
        self,
        topic: str,
        *,
        scene_ids: Iterable[str] | None = None,
        mode: str = "selected",
    ) -> dict[str, Any]:
        if mode not in {"selected", "missing", "regenerate"}:
            raise ValidationError(
                "audio generation mode must be selected, missing, or regenerate"
            )
        context = self._context(topic, require_approved=True)
        requested = set(scene_ids or ())
        known = {item["scene_id"] for item in context["scenes"]}
        unknown = sorted(requested - known)
        if unknown:
            raise ValidationError(
                "unknown audio scene IDs: " + ", ".join(unknown)
            )
        if mode == "missing":
            selected = [
                item
                for item in context["scenes"]
                if not self._has_current_audio(topic, item)
            ]
        else:
            if not requested:
                raise ValidationError("scene_ids must select at least one scene")
            selected = [
                item for item in context["scenes"] if item["scene_id"] in requested
            ]
        force = mode == "regenerate"
        results = [
            self._generate_scene(topic, item, context, force=force)
            for item in selected
        ]
        return {
            "topic": topic,
            "mode": mode,
            "generated": results,
            "scene_count": len(results),
        }

    def replace_manual(
        self,
        topic: str,
        scene_id: str,
        *,
        filename: str,
        audio_bytes: bytes,
    ) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        scene = self._scene(context, scene_id)
        audio_format = _format_from_filename(filename)
        source_probe = self.processor.probe_bytes(audio_bytes, audio_format)
        request = self._request(context, scene)
        response = AudioProviderResponse(
            audio_bytes=audio_bytes,
            provider="manual",
            model="manual-import",
            voice=request.profile.voice_id,
            audio_format=audio_format,
            sample_rate_hz=source_probe.sample_rate_hz,
            channels=source_probe.channels,
            elapsed_ms=0,
            attempt_count=1,
            response_metadata={"original_filename": Path(filename).name},
        )
        result = self._publish_response(
            request,
            response,
            source_type="manual",
            original_filename=Path(filename).name,
            cache_key=None,
        )
        return result

    def approve(
        self,
        topic: str,
        scene_id: str,
        revision_id: str | None = None,
        *,
        approved_by: str = "workspace",
    ) -> dict[str, Any]:
        selection = self.store.selection(topic, scene_id)
        selected = revision_id or selection.get("draft_revision_id")
        if not isinstance(selected, str):
            raise ValidationError("audio scene has no draft revision to approve")
        approval = self.store.approve_revision(
            topic,
            scene_id,
            selected,
            approved_at=self._timestamp(),
            approved_by=approved_by,
        )
        return {"topic": topic, "scene_id": scene_id, "approval": approval}

    def audio_content(
        self,
        topic: str,
        revision_id: str,
    ) -> tuple[bytes, str]:
        revision = self.store.load_revision(topic, revision_id)
        content_type = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "aac": "audio/aac",
            "m4a": "audio/mp4",
            "flac": "audio/flac",
            "opus": "audio/ogg",
        }.get(revision.audio_format, "application/octet-stream")
        return self.store.audio_path(topic, revision).read_bytes(), content_type

    def build_manifest(self, topic: str) -> dict[str, Any]:
        context = self._context(topic, require_approved=True)
        revisions: list[AudioRevision] = []
        wav_parts: list[bytes] = []
        for scene in context["scenes"]:
            selection = self.store.selection(topic, scene["scene_id"])
            revision_id = selection.get("approved_revision_id")
            if not isinstance(revision_id, str):
                raise ValidationError(
                    f"scene audio is not approved: {scene['scene_id']}"
                )
            revision = self.store.load_revision(topic, revision_id)
            if revision.final_script_revision_id != context["final_id"]:
                raise ValidationError(
                    f"scene audio is stale for final script: {scene['scene_id']}"
                )
            if revision.scene_script_revision_id != scene["script_id"]:
                raise ValidationError(
                    f"scene audio is stale for scene script: {scene['scene_id']}"
                )
            if revision.audio_format != "wav":
                raise ValidationError("approved intermediate audio must be WAV")
            report = self.store.load_validation(topic, revision_id)
            if report is None or not report.valid:
                raise ValidationError(
                    f"scene audio validation is missing: {scene['scene_id']}"
                )
            revisions.append(revision)
            wav_parts.append(self.store.audio_path(topic, revision).read_bytes())
        concatenated = self.processor.concatenate_wav(wav_parts)
        config = self._config(topic)
        final_audio = self.processor.encode_final(
            concatenated.audio_bytes,
            context["profile"],
            final_format=config.tts.final_format,
            bitrate_kbps=config.tts.bitrate_kbps,
        )
        created_at = self._timestamp()
        manifest_id = self._id_factory("audio_manifest")
        root = self.output_dir / topic / "text_factory" / "audio" / "final"
        root.mkdir(parents=True, exist_ok=True)
        extension = ".wav" if config.tts.final_format == "wav" else ".aac"
        final_path = root / f"{manifest_id}{extension}"
        atomic_write_bytes(final_path, final_audio.audio_bytes)
        segments: list[AudioSegment] = []
        cursor = 0.0
        for scene, revision in zip(context["scenes"], revisions, strict=True):
            start = round(cursor, 4)
            end = round(start + revision.duration_sec, 4)
            segments.append(
                AudioSegment(
                    scene_id=scene["scene_id"],
                    audio_revision_id=revision.audio_revision_id,
                    text=scene["text"],
                    text_sha256=revision.text_sha256,
                    start_sec=start,
                    end_sec=end,
                    duration_sec=round(end - start, 4),
                    audio_path=revision.source_path,
                    provider_alignment=revision.alignment,
                )
            )
            cursor = end
        manifest = AudioManifest(
            topic=topic,
            final_script_revision_id=context["final_id"],
            segments=tuple(segments),
            total_duration_sec=round(cursor, 4),
            output_format=config.tts.final_format,
            sample_rate_hz=final_audio.probe.sample_rate_hz,
            channels=final_audio.probe.channels,
            concatenated_path=final_path.relative_to(
                self.output_dir / topic / "text_factory" / "audio"
            ).as_posix(),
            concatenated_sha256=hashlib.sha256(final_audio.audio_bytes).hexdigest(),
            created_at=created_at,
            manifest_id=manifest_id,
        )
        self.store.save_manifest(manifest)
        return manifest.to_dict()

    def final_content(self, topic: str) -> tuple[bytes, str]:
        manifest = self.store.load_manifest(topic)
        if not manifest or not isinstance(manifest.get("concatenated_path"), str):
            raise ValidationError("audio manifest is missing")
        root = self.output_dir / topic / "text_factory" / "audio"
        path = (root / manifest["concatenated_path"]).resolve()
        if root.resolve() not in path.parents or not path.is_file():
            raise ValidationError("manifest audio path is invalid")
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != manifest["concatenated_sha256"]:
            raise ValidationError("manifest audio checksum does not match")
        content_type = (
            "audio/wav"
            if manifest["output_format"] == "wav"
            else "audio/aac"
        )
        return payload, content_type

    def _generate_scene(
        self,
        topic: str,
        scene: dict[str, Any],
        context: dict[str, Any],
        *,
        force: bool,
    ) -> dict[str, Any]:
        request = self._request(context, scene)
        cached = None if force else self.store.cached_revision(
            topic,
            request.request_fingerprint,
        )
        if cached is not None:
            payload = self.store.audio_path(topic, cached).read_bytes()
            copy = self._revision_from_cache(request, cached, payload)
            self.store.publish_revision(copy, payload)
            cached_report = self.store.load_validation(
                topic,
                cached.audio_revision_id,
            )
            if cached_report is not None:
                self.store.save_validation(
                    topic,
                    AudioValidationReport(
                        audio_revision_id=copy.audio_revision_id,
                        audio_sha256=copy.audio_sha256,
                        status=cached_report.status,
                        valid=cached_report.valid,
                        errors=cached_report.errors,
                        warnings=cached_report.warnings,
                        metrics=dict(cached_report.metrics),
                        validator_version=cached_report.validator_version,
                        created_at=self._timestamp(),
                    ),
                )
            return {"cache_hit": True, "revision": copy.to_dict()}
        provider = self._provider(request.profile)
        response = provider.synthesize(request)
        result = self._publish_response(
            request,
            response,
            source_type="generated",
            original_filename=None,
            cache_key=request.request_fingerprint,
        )
        result["cache_hit"] = False
        return result

    def _publish_response(
        self,
        request: AudioGenerationRequest,
        response: AudioProviderResponse,
        *,
        source_type: str,
        original_filename: str | None,
        cache_key: str | None,
    ) -> dict[str, Any]:
        generated = self._new_revision(
            request,
            response,
            response.audio_bytes,
            source_type=source_type,
            state="generated",
            audio_format=response.audio_format,
            probe=self.processor.probe_bytes(
                response.audio_bytes,
                response.audio_format,
                sample_rate_hz=response.sample_rate_hz,
                channels=response.channels,
            ),
            parent_id=None,
            original_filename=original_filename,
        )
        self.store.publish_revision(generated, response.audio_bytes)
        processed = self.processor.normalize(
            response.audio_bytes,
            response.audio_format,
            request.profile,
            source_sample_rate_hz=response.sample_rate_hz,
            source_channels=response.channels,
        )
        normalized_response = AudioProviderResponse(
            audio_bytes=processed.audio_bytes,
            provider=response.provider,
            model=response.model,
            voice=response.voice,
            audio_format="wav",
            sample_rate_hz=processed.probe.sample_rate_hz,
            channels=processed.probe.channels,
            elapsed_ms=response.elapsed_ms,
            attempt_count=response.attempt_count,
            request_id=response.request_id,
            character_cost=response.character_cost,
            estimated_cost_usd=response.estimated_cost_usd,
            cost_estimate=response.cost_estimate,
            alignment=response.alignment,
            response_metadata={
                **response.response_metadata,
                "processing": processed.processing,
            },
        )
        normalized = self._new_revision(
            request,
            normalized_response,
            processed.audio_bytes,
            source_type="normalized",
            state="draft",
            audio_format="wav",
            probe=processed.probe,
            parent_id=generated.audio_revision_id,
            original_filename=original_filename,
        )
        self.store.publish_revision(
            normalized,
            processed.audio_bytes,
            cache_key=cache_key,
        )
        report = self._validation_report(request, normalized, processed.probe)
        self.store.save_validation(topic=request.topic, report=report)
        return {
            "source_revision": generated.to_dict(),
            "revision": normalized.to_dict(),
            "validation": report.to_dict(),
        }

    def _new_revision(
        self,
        request: AudioGenerationRequest,
        response: AudioProviderResponse,
        audio_bytes: bytes,
        *,
        source_type: str,
        state: str,
        audio_format: str,
        probe: AudioProbe,
        parent_id: str | None,
        original_filename: str | None,
    ) -> AudioRevision:
        revision_id = self._id_factory("audio")
        source_path = self.store.new_revision_paths(
            request.topic,
            request.scene_id,
            revision_id,
            audio_format,
        )[0]
        return AudioRevision(
            audio_revision_id=revision_id,
            topic=request.topic,
            final_script_revision_id=request.final_script_revision_id,
            scene_id=request.scene_id,
            scene_script_revision_id=request.scene_script_revision_id,
            text_sha256=request.text_sha256,
            request_fingerprint=request.request_fingerprint,
            provider=response.provider,
            model=response.model,
            voice=response.voice,
            voice_settings=request.profile.voice_settings,
            request_id=response.request_id,
            duration_sec=probe.duration_sec,
            audio_format=audio_format,
            sample_rate_hz=probe.sample_rate_hz,
            channels=probe.channels,
            audio_sha256=hashlib.sha256(audio_bytes).hexdigest(),
            generation_time_sec=response.elapsed_ms / 1000,
            cost_metadata={
                "character_cost": response.character_cost,
                "estimated_cost_usd": response.estimated_cost_usd,
                "cost_estimate": response.cost_estimate,
                "attempt_count": response.attempt_count,
                "response": response.response_metadata,
            },
            source_type=source_type,
            state=state,
            source_path=source_path,
            alignment=response.alignment,
            created_at=self._timestamp(),
            parent_audio_revision_id=parent_id,
            original_filename=original_filename,
        )

    def _revision_from_cache(
        self,
        request: AudioGenerationRequest,
        cached: AudioRevision,
        payload: bytes,
    ) -> AudioRevision:
        revision_id = self._id_factory("audio")
        source_path = self.store.new_revision_paths(
            request.topic,
            request.scene_id,
            revision_id,
            cached.audio_format,
        )[0]
        return AudioRevision(
            **{
                **cached.to_dict(),
                "audio_revision_id": revision_id,
                "topic": request.topic,
                "final_script_revision_id": request.final_script_revision_id,
                "scene_id": request.scene_id,
                "scene_script_revision_id": request.scene_script_revision_id,
                "text_sha256": request.text_sha256,
                "request_fingerprint": request.request_fingerprint,
                "source_type": "cache",
                "state": "draft",
                "source_path": source_path,
                "audio_sha256": hashlib.sha256(payload).hexdigest(),
                "created_at": self._timestamp(),
                "parent_audio_revision_id": None,
            }
        )

    def _validation_report(
        self,
        request: AudioGenerationRequest,
        revision: AudioRevision,
        probe: AudioProbe,
    ) -> AudioValidationReport:
        config = self._config(request.topic).tts
        scene = self.workspace.scene_editor.get_scene(
            request.topic,
            request.scene_id,
        ).scene or {}
        expected = scene.get("duration_sec_estimate")
        errors: list[str] = []
        warnings: list[str] = []
        if not probe.decodable or probe.duration_sec <= 0:
            errors.append("audio is not decodable or has zero duration")
        if probe.sample_rate_hz != request.profile.sample_rate_hz:
            errors.append("normalized audio sample rate does not match profile")
        if probe.channels != request.profile.channels:
            errors.append("normalized audio channel count does not match profile")
        if (
            probe.peak_dbfs is not None
            and probe.peak_dbfs > request.profile.true_peak_dbfs + 0.2
        ):
            errors.append("audio peak is clipping")
        if (
            probe.max_silence_sec is not None
            and probe.max_silence_sec > config.max_silence_sec
        ):
            warnings.append(
                "audio contains silence longer than the configured maximum"
            )
        if isinstance(expected, (int, float)) and expected > 0:
            ratio = abs(probe.duration_sec - float(expected)) / float(expected)
            if ratio > config.duration_tolerance_ratio:
                warnings.append(
                    "audio duration differs from the scene estimate by "
                    f"{ratio:.0%}"
                )
        if probe.integrated_loudness_lufs is None:
            warnings.append("integrated loudness measurement is unavailable")
        status = "failed" if errors else ("warning" if warnings else "passed")
        return AudioValidationReport(
            audio_revision_id=revision.audio_revision_id,
            audio_sha256=revision.audio_sha256,
            status=status,
            valid=not errors,
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics={
                **probe.to_dict(),
                "expected_duration_sec": expected,
                "max_silence_sec": config.max_silence_sec,
            },
            validator_version=AUDIO_VALIDATOR_VERSION,
            created_at=self._timestamp(),
        )

    def _request(
        self,
        context: dict[str, Any],
        scene: dict[str, Any],
    ) -> AudioGenerationRequest:
        effective, ids = _apply_pronunciation(
            scene["text"],
            context["pronunciation"],
            provider=context["profile"].provider,
        )
        index = context["scenes"].index(scene)
        previous_text = (
            context["scenes"][index - 1]["text"] if index > 0 else None
        )
        next_text = (
            context["scenes"][index + 1]["text"]
            if index + 1 < len(context["scenes"])
            else None
        )
        return AudioGenerationRequest(
            topic=context["topic"],
            final_script_revision_id=context["final_id"],
            scene_id=scene["scene_id"],
            scene_script_revision_id=scene["script_id"],
            text=scene["text"],
            effective_text=effective,
            profile=context["profile"],
            previous_text=previous_text,
            next_text=next_text,
            pronunciation_entry_ids=ids,
        )

    def _context(
        self,
        topic: str,
        *,
        require_approved: bool,
    ) -> dict[str, Any]:
        workspace = self.workspace.get_workspace(topic)
        final_id = workspace.final_script.summary.approved_revision_id
        if require_approved and final_id is None:
            raise ValidationError(
                "approved final script is required before audio generation"
            )
        scenes: list[dict[str, Any]] = []
        script_by_id = {
            script.scene_id: script for script in workspace.scene_scripts
        }
        for scene in workspace.scenes.scenes:
            script = script_by_id[scene.scene_id]
            script_id = script.summary.approved_revision_id
            text: str | None = None
            if script_id is not None:
                revision = self.workspace.editor.revision_store.load_revision(
                    topic,
                    ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene.scene_id),
                    script_id,
                )
                if isinstance(revision.content, dict):
                    narration = revision.content.get("narration")
                    if isinstance(narration, str) and narration.strip():
                        viewer_text = strip_source_anchors(narration)
                        if viewer_text:
                            text = viewer_text
            if require_approved and (script_id is None or text is None):
                raise ValidationError(
                    f"approved scene script is required: {scene.scene_id}"
                )
            scene_content = scene.scene or {}
            scenes.append(
                {
                    "scene_id": scene.scene_id,
                    "title": scene_content.get("title") or scene.scene_id,
                    "duration_sec_estimate": scene_content.get(
                        "duration_sec_estimate"
                    ),
                    "script_id": script_id,
                    "text": text,
                    "final_id": final_id,
                }
            )
        return {
            "topic": topic,
            "final_id": final_id,
            "profile": self._profile(topic),
            "pronunciation": self.store.list_pronunciation(topic),
            "scenes": scenes,
        }

    def _provider(self, profile: VoiceProfile) -> AudioProvider:
        settings = self.operator_settings.get_settings()["settings"]
        return self._provider_factory(
            profile,
            api_key=self.operator_settings.reveal_secret("tts_api_key"),
            timeout_sec=settings.get("tts_timeout_sec", 60),
            retry_count=settings["retry_count"],
        )

    def _config(self, topic: str):
        return load_generation_config(resolve_topic_path(self.data_dir, topic))

    def _profile(self, topic: str) -> VoiceProfile:
        config = self._config(topic).tts
        return VoiceProfile(
            provider=config.provider,
            model=config.model,
            voice_id=config.voice,
            voice_name=config.voice_name,
            language=config.language,
            output_format=config.output_format,
            sample_rate_hz=config.sample_rate_hz,
            channels=config.channels,
            speed=config.speed,
            stability=config.stability,
            similarity_boost=config.similarity_boost,
            style=config.style,
            speaker_boost=config.speaker_boost,
            normalize_loudness=config.normalize_loudness,
            loudness_target_lufs=config.loudness_target_lufs,
            true_peak_dbfs=config.true_peak_dbfs,
            trim_silence=config.trim_silence,
        )

    def _has_current_audio(self, topic: str, scene: dict[str, Any]) -> bool:
        selection = self.store.selection(topic, scene["scene_id"])
        revision_id = (
            selection.get("draft_revision_id")
            or selection.get("approved_revision_id")
        )
        if not isinstance(revision_id, str):
            return False
        revision = self.store.load_revision(topic, revision_id)
        return (
            revision.final_script_revision_id == scene["final_id"]
            and revision.scene_script_revision_id == scene["script_id"]
        )

    @staticmethod
    def _scene(context: dict[str, Any], scene_id: str) -> dict[str, Any]:
        try:
            return next(
                item for item in context["scenes"] if item["scene_id"] == scene_id
            )
        except StopIteration as exc:
            raise ValidationError(f"unknown scene: {scene_id}") from exc

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        )


def _apply_pronunciation(
    text: str,
    entries: Iterable[PronunciationEntry],
    *,
    provider: str,
) -> tuple[str, tuple[str, ...]]:
    effective = text
    used: list[str] = []
    for entry in entries:
        if not entry.enabled:
            continue
        replacement = (
            entry.provider_alias
            if provider == "elevenlabs" and entry.provider_alias
            else entry.replacement
        )
        pattern = re.compile(
            r"(?<!\w)" + re.escape(entry.term) + r"(?!\w)",
            flags=re.IGNORECASE,
        )
        effective, count = pattern.subn(replacement, effective)
        if count:
            used.append(entry.entry_id)
    return effective, tuple(used)


def _format_from_filename(filename: str) -> str:
    suffix = Path(filename).suffix.casefold().lstrip(".")
    if suffix == "wave":
        suffix = "wav"
    if suffix not in {"wav", "mp3", "aac", "m4a", "flac", "opus"}:
        raise ValidationError("manual audio file format is unsupported")
    return suffix


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"
