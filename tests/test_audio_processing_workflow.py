"""Verify audio processing, review and reuse of narration."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.application.audio import AudioStore, AudioWorkflowService
from core.domain.audio import AudioGenerationRequest, VoiceProfile
from core.production.audio.audio_processor import AudioProcessor
from core.production.audio.providers.mock_provider import MockAudioProvider
from exceptions.validation import ValidationError
from ui.backend.workspace_api import ROUTES, WorkspaceApi


FINAL_REVISION = "rev_final_approved"


class _Ids:
    def __init__(self) -> None:
        self.value = 0

    def __call__(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_{self.value:04d}"


class _RevisionStore:
    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = texts

    def load_revision(self, topic, artifact_ref, revision_id):
        del topic, revision_id
        return SimpleNamespace(
            content={"narration": self.texts[artifact_ref.item_id]}
        )


class _Workspace:
    def __init__(
        self,
        data_dir: Path,
        output_dir: Path,
        texts: dict[str, str],
    ) -> None:
        self.data_dir = data_dir
        self.output_dir = output_dir
        self.editor = SimpleNamespace(revision_store=_RevisionStore(texts))
        self.scene_editor = SimpleNamespace(get_scene=self._get_scene)
        self._texts = texts

    def get_workspace(self, topic: str):
        scenes = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                scene={
                    "title": scene_id.replace("_", " ").title(),
                    "duration_sec_estimate": 20,
                },
            )
            for scene_id in self._texts
        )
        scripts = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                summary=SimpleNamespace(
                    approved_revision_id=f"rev_script_{scene_id}"
                ),
            )
            for scene_id in self._texts
        )
        return SimpleNamespace(
            final_script=SimpleNamespace(
                summary=SimpleNamespace(approved_revision_id=FINAL_REVISION)
            ),
            scenes=SimpleNamespace(scenes=scenes),
            scene_scripts=scripts,
        )

    def _get_scene(self, topic: str, scene_id: str):
        del topic
        return SimpleNamespace(scene={"duration_sec_estimate": 20})


class _Settings:
    def get_settings(self):
        return {
            "settings": {
                "ffmpeg_path": "ffmpeg",
                "retry_count": 2,
                "tts_timeout_sec": 60,
            }
        }

    def reveal_secret(self, field: str):
        assert field == "tts_api_key"
        return None


@pytest.fixture
def audio_service(tmp_path: Path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_dir = data_dir / "audio_demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text(
        "tts:\n  final_format: wav\n",
        encoding="utf-8",
    )
    texts = {
        "scene_one": "NASA opens the story.",
        "scene_two": "The second scene reaches a conclusion.",
    }
    workspace = _Workspace(data_dir, output_dir, texts)
    service = AudioWorkflowService(
        workspace_service=workspace,
        store=AudioStore(data_dir=data_dir, output_dir=output_dir),
        operator_settings=_Settings(),
        clock=lambda: datetime(2026, 7, 31, tzinfo=timezone.utc),
        id_factory=_Ids(),
    )
    return service


def test_wav_normalization_probe_and_concatenation() -> None:
    profile = VoiceProfile(sample_rate_hz=22050, channels=1)
    request = AudioGenerationRequest(
        topic="demo",
        final_script_revision_id="rev_final",
        scene_id="scene_one",
        scene_script_revision_id="rev_scene",
        text="Short narration",
        effective_text="Short narration",
        profile=profile,
    )
    response = MockAudioProvider().synthesize(request)
    processor = AudioProcessor()

    normalized = processor.normalize(response.audio_bytes, "wav", profile)
    combined = processor.concatenate_wav(
        [normalized.audio_bytes, normalized.audio_bytes]
    )

    assert normalized.probe.sample_rate_hz == 22050
    assert normalized.probe.channels == 1
    assert normalized.probe.codec == "pcm_s16le"
    assert combined.probe.duration_sec == pytest.approx(
        normalized.probe.duration_sec * 2,
        abs=0.001,
    )


def test_audio_processor_rejects_wrong_signature_and_corrupt_wav() -> None:
    processor = AudioProcessor()
    with pytest.raises(ValidationError, match="signature"):
        processor.probe_bytes(b"not a wav", "wav")
    with pytest.raises(ValidationError, match="unreadable"):
        processor.probe_bytes(b"RIFF\x00\x00\x00\x00WAVEbad", "wav")


def test_ffprobe_metadata_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps(
        {
            "streams": [
                {"codec_name": "mp3", "sample_rate": "44100", "channels": 2}
            ],
            "format": {"duration": "4.25"},
        }
    )

    def runner(command, **kwargs):
        del command, kwargs
        return subprocess.CompletedProcess([], 0, stdout=payload, stderr="")

    monkeypatch.setattr(
        "core.production.audio.audio_processor.shutil.which",
        lambda name: f"C:/tools/{name}.exe",
    )
    probe = AudioProcessor(runner=runner).probe_bytes(b"ID3mock", "mp3")

    assert probe.duration_sec == 4.25
    assert probe.sample_rate_hz == 44100
    assert probe.channels == 2


def test_generation_cache_preserves_approved_revision(audio_service) -> None:
    first = audio_service.generate(
        "audio_demo", scene_ids=["scene_one"], mode="selected"
    )["generated"][0]
    first_id = first["revision"]["audio_revision_id"]
    assert first["validation"]["status"] == "warning"
    audio_service.approve("audio_demo", "scene_one", first_id)

    cached = audio_service.generate(
        "audio_demo", scene_ids=["scene_one"], mode="selected"
    )["generated"][0]
    regenerated = audio_service.generate(
        "audio_demo", scene_ids=["scene_one"], mode="regenerate"
    )["generated"][0]
    selection = audio_service.store.selection("audio_demo", "scene_one")

    assert cached["cache_hit"] is True
    assert cached["revision"]["source_type"] == "cache"
    assert regenerated["cache_hit"] is False
    assert selection["approved_revision_id"] == first_id
    assert selection["draft_revision_id"] == regenerated["revision"][
        "audio_revision_id"
    ]


def test_source_anchors_never_reach_tts_or_audio_manifest(audio_service) -> None:
    source_text = "NASA [source:source_001] opens the verified story."
    viewer_text = "NASA opens the verified story."
    audio_service.workspace._texts["scene_one"] = source_text

    workspace = audio_service.get_workspace("audio_demo")
    generated = audio_service.generate("audio_demo", mode="missing")["generated"]
    revisions = {item["revision"]["scene_id"]: item["revision"] for item in generated}
    revision = revisions["scene_one"]
    for scene_id, item in revisions.items():
        audio_service.approve(
            "audio_demo",
            scene_id,
            item["audio_revision_id"],
        )

    manifest = audio_service.build_manifest("audio_demo")

    assert workspace["scenes"][0]["text"] == viewer_text
    assert revision["text_sha256"] == hashlib.sha256(
        viewer_text.encode("utf-8")
    ).hexdigest()
    assert manifest["segments"][0]["text"] == viewer_text
    assert "[source:" not in json.dumps(manifest, ensure_ascii=False)


def test_audio_revision_checksum_streams_file(
    audio_service,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    generated = audio_service.generate(
        "audio_demo",
        scene_ids=["scene_one"],
        mode="missing",
    )["generated"][0]
    revision_id = generated["revision"]["audio_revision_id"]

    def refuse_read_bytes(path: Path) -> bytes:
        raise AssertionError(f"audio checksum must stream: {path}")

    monkeypatch.setattr(Path, "read_bytes", refuse_read_bytes)

    revision = audio_service.store.load_revision(
        "audio_demo",
        revision_id,
    )

    assert revision.audio_revision_id == revision_id


def test_manual_replacement_and_pronunciation_preview(audio_service) -> None:
    audio_service.save_pronunciation(
        "audio_demo",
        [
            {
                "entry_id": "nasa",
                "term": "NASA",
                "replacement": "N A S A",
                "language": "en",
                "notes": "Spell the acronym",
                "enabled": True,
                "provider_alias": "Nah-sah",
            }
        ],
    )
    preview = audio_service.pronunciation_preview(
        "audio_demo", "NASA and NASA-like missions"
    )
    generated = audio_service.generate(
        "audio_demo", scene_ids=["scene_one"], mode="regenerate"
    )["generated"][0]
    source = audio_service.store.load_revision(
        "audio_demo", generated["source_revision"]["audio_revision_id"]
    )
    payload = audio_service.store.audio_path("audio_demo", source).read_bytes()

    manual = audio_service.replace_manual(
        "audio_demo",
        "scene_one",
        filename="narration.wav",
        audio_bytes=payload,
    )

    assert preview["effective_text"] == "N A S A and N A S A-like missions"
    assert preview["pronunciation_entry_ids"] == ["nasa"]
    assert manual["source_revision"]["source_type"] == "manual"
    assert manual["revision"]["source_type"] == "normalized"
    with pytest.raises(ValidationError, match="signature"):
        audio_service.replace_manual(
            "audio_demo",
            "scene_one",
            filename="broken.wav",
            audio_bytes=b"broken",
        )


def test_manifest_has_stable_scene_timing(audio_service) -> None:
    generated = audio_service.generate("audio_demo", mode="missing")["generated"]
    for item in generated:
        revision = item["revision"]
        audio_service.approve(
            "audio_demo",
            revision["scene_id"],
            revision["audio_revision_id"],
        )

    manifest = audio_service.build_manifest("audio_demo")
    payload, content_type = audio_service.final_content("audio_demo")

    assert [item["scene_id"] for item in manifest["segments"]] == [
        "scene_one",
        "scene_two",
    ]
    assert manifest["segments"][0]["start_sec"] == 0
    assert manifest["segments"][0]["end_sec"] == manifest["segments"][1][
        "start_sec"
    ]
    assert manifest["total_duration_sec"] > 0
    assert payload.startswith(b"RIFF")
    assert content_type == "audio/wav"


def test_audio_api_routes_map_json_and_binary_requests() -> None:
    calls: list[tuple] = []

    class AudioApi:
        def get_workspace(self, topic):
            calls.append(("workspace", topic))
            return {"topic": topic}

        def generate(self, topic, *, scene_ids, mode):
            calls.append(("generate", topic, scene_ids, mode))
            return {"scene_count": len(scene_ids)}

        def replace_manual(self, topic, scene_id, *, filename, audio_bytes):
            calls.append(("replace", topic, scene_id, filename, audio_bytes))
            return {"source_type": "manual"}

    router = object.__new__(WorkspaceApi)
    router.audio = AudioApi()

    workspace, status = router._execute(
        "audio",
        {"topic_id": "demo"},
        {},
        lambda: {},
        lambda: b"",
    )
    generated, generated_status = router._execute(
        "audio_generate",
        {"topic_id": "demo"},
        {},
        lambda: {"scene_ids": ["scene_one"], "mode": "selected"},
        lambda: b"",
    )
    replaced, replaced_status = router._execute(
        "audio_replace",
        {"topic_id": "demo", "scene_id": "scene_one"},
        {"filename": ["voice.wav"]},
        lambda: {},
        lambda: b"RIFFaudio",
    )

    audio_actions = {route.action for route in ROUTES if "audio" in route.action}
    assert {
        "audio",
        "audio_profile_save",
        "audio_generate",
        "audio_pronunciation_save",
        "audio_pronunciation_preview",
        "audio_replace",
        "audio_approve",
        "audio_revision_content",
        "audio_manifest",
        "audio_final_content",
    } <= audio_actions
    assert (workspace, status) == ({"topic": "demo"}, 200)
    assert (generated, generated_status) == ({"scene_count": 1}, 201)
    assert (replaced, replaced_status) == ({"source_type": "manual"}, 201)
    assert calls[-1] == (
        "replace",
        "demo",
        "scene_one",
        "voice.wav",
        b"RIFFaudio",
    )
