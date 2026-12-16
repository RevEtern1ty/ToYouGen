"""Exercise recovery from interrupted writes and workflow failures."""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.application.assets.streaming_ingest import (
    INGEST_CHUNK_BYTES,
    stage_upload,
)
from core.application.jobs.resource_scheduler import (
    ResourceBudget,
    ResourceScheduler,
)
from core.application.operator.settings_service import OperatorSettingsService
from core.application.operator.storage_policy_service import StoragePolicyService
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.path_policy import (
    PathBudget,
    ShortIdAllocator,
    native_path,
)
from core.production.video.tool_resolver import MediaToolResolver
from exceptions.validation import ValidationError


class _BoundedStream(io.BytesIO):
    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)
        self.read_sizes: list[int] = []

    def read(self, size: int = -1) -> bytes:
        self.read_sizes.append(size)
        if size < 0 or size > INGEST_CHUNK_BYTES:
            raise AssertionError("upload ingest attempted an unbounded read")
        return super().read(size)


def _settings(tmp_path: Path) -> OperatorSettingsService:
    return OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "data" / ".toyougen" / "settings.json",
        secrets_path=tmp_path / "data" / ".toyougen" / "secrets.json",
    )


def test_path_budget_short_ids_and_long_atomic_publication(tmp_path: Path) -> None:
    budget = PathBudget(max_path=100, max_component=40)
    diagnostics = budget.diagnose(tmp_path / ("component" * 20))
    assert diagnostics.within_budget is False
    assert diagnostics.absolute_length > diagnostics.path_budget

    allocator = ShortIdAllocator(digest_length=10)
    first = allocator.allocate("revision-one", prefix="r")
    assert first == allocator.allocate("revision-one", prefix="r")
    assert first != allocator.allocate("revision-two", prefix="r")

    long_root = tmp_path / ("a" * 48) / ("b" * 48) / ("c" * 48) / ("d" * 48)
    target = long_root / "state.json"
    atomic_write_text(target, "long-path-ok")
    with open(native_path(target), "r", encoding="utf-8") as stream:
        assert stream.read() == "long-path-ok"
    shutil.rmtree(native_path(tmp_path / ("a" * 48)))


def test_streaming_ingest_hashes_chunks_publishes_and_cleans(tmp_path: Path) -> None:
    payload = (b"streaming-payload-" * 10000) + b"end"
    source = _BoundedStream(payload)
    upload = stage_upload(
        source,
        content_length=len(payload),
        max_bytes=len(payload),
        temp_root=tmp_path / "ingest",
    )
    assert upload.size_bytes == len(payload)
    assert upload.content_sha256 == hashlib.sha256(payload).hexdigest()
    assert max(source.read_sizes) <= INGEST_CHUNK_BYTES

    target = tmp_path / "published" / "asset.bin"
    upload.publish_to(target)
    assert target.read_bytes() == payload
    upload.cleanup()
    assert not upload.path.exists()


def test_streaming_ingest_cleans_partial_disconnect(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ended before Content-Length"):
        stage_upload(
            _BoundedStream(b"short"),
            content_length=100,
            max_bytes=100,
            temp_root=tmp_path / "ingest",
        )
    assert not list((tmp_path / "ingest").glob("*.part"))


def test_streaming_ingest_disk_preflight_includes_safety_margin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content_length = 4096
    reserve = 16 * 1024 * 1024
    monkeypatch.setattr(
        "core.application.assets.streaming_ingest.shutil.disk_usage",
        lambda _path: SimpleNamespace(free=reserve + content_length - 1),
    )

    with pytest.raises(ValidationError, match="insufficient disk space"):
        stage_upload(
            io.BytesIO(b"x" * content_length),
            content_length=content_length,
            max_bytes=content_length,
            temp_root=tmp_path / "ingest",
        )


def test_resource_scheduler_bounds_queue_and_serializes_render() -> None:
    scheduler = ResourceScheduler(
        ResourceBudget(
            max_running=2,
            max_queue=1,
            provider_workers=1,
            io_workers=1,
            cpu_workers=1,
            render_workers=1,
        )
    )
    release = threading.Event()
    started = threading.Event()
    counter_lock = threading.Lock()
    active_render = 0
    maximum_render = 0

    def render_operation() -> str:
        nonlocal active_render, maximum_render
        with counter_lock:
            active_render += 1
            maximum_render = max(maximum_render, active_render)
        started.set()
        release.wait(timeout=5)
        with counter_lock:
            active_render -= 1
        return "rendered"

    first = scheduler.submit("render-1", "render", render_operation)
    assert started.wait(timeout=2)
    second = scheduler.submit("render-2", "render", render_operation)
    cpu = scheduler.submit(
        "cpu-1",
        "cpu",
        lambda: (release.wait(timeout=5), "cpu")[1],
    )
    with pytest.raises(ValidationError, match="queue is full"):
        scheduler.submit("overflow", "io", lambda: None)

    snapshot = scheduler.snapshot()
    assert snapshot["max_running"] == 2
    assert snapshot["resources"]["render"]["limit"] == 1
    release.set()
    assert first.result(timeout=5) == "rendered"
    assert second.result(timeout=5) == "rendered"
    assert cpu.result(timeout=5) == "cpu"
    assert maximum_render == 1
    scheduler.shutdown()


def test_media_tool_resolver_precedence_and_probe(tmp_path: Path, monkeypatch) -> None:
    suffix = ".exe" if os.name == "nt" else ""
    ffmpeg = tmp_path / f"ffmpeg{suffix}"
    ffprobe = tmp_path / f"ffprobe{suffix}"
    ffmpeg.write_bytes(b"fixture")
    ffprobe.write_bytes(b"fixture")
    monkeypatch.setenv("TOYOUGEN_FFMPEG_PATH", "ignored-environment-ffmpeg")
    monkeypatch.setenv("TOYOUGEN_FFPROBE_PATH", "ignored-environment-ffprobe")

    def runner(arguments, **kwargs):
        del kwargs
        name = Path(arguments[0]).stem.casefold()
        return subprocess.CompletedProcess(
            arguments,
            0,
            stdout=f"{name} version test-1.0\n",
            stderr="",
        )

    result = MediaToolResolver(
        application_roots=(tmp_path,),
        environment={},
        path_lookup=lambda value: None,
        runner=runner,
    ).resolve()
    assert result.ready is True
    assert result.source == "application_local"
    assert result.ffmpeg_path == str(ffmpeg.resolve())
    assert result.ffprobe_path == str(ffprobe.resolve())

    invalid = MediaToolResolver(
        explicit_ffmpeg=str(tmp_path / "missing-ffmpeg"),
        application_roots=(tmp_path,),
        environment={},
        path_lookup=lambda value: None,
        runner=runner,
    ).resolve()
    assert invalid.status == "INVALID"
    assert invalid.source == "explicit"


def test_storage_cleanup_requires_preview_and_preserves_protected_data(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    data_file = tmp_path / "data" / "demo" / "topic.yaml"
    export_file = tmp_path / "exports" / "demo" / "final.mp4"
    backup_file = tmp_path / "backups" / "demo.tygbackup"
    cache_file = tmp_path / "cache" / "provider.bin"
    ingest_file = tmp_path / "output" / ".ingest" / "stale.part"
    active_job = tmp_path / "output" / ".jobs" / "job_active.json"
    active_log = tmp_path / "output" / ".jobs" / "logs" / "job_active.log"
    for path, content in (
        (data_file, b"project"),
        (export_file, b"export"),
        (backup_file, b"backup"),
        (cache_file, b"cache"),
        (ingest_file, b"partial"),
        (active_log, b"active log"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    active_job.write_text(
        '{"job_id":"job_active","status":"RUNNING"}',
        encoding="utf-8",
    )
    old = (datetime.now(timezone.utc) - timedelta(days=60)).timestamp()
    os.utime(cache_file, (old, old))
    os.utime(ingest_file, (old, old))
    os.utime(active_log, (old, old))

    service = StoragePolicyService(settings)
    inventory = service.inventory()
    by_path = {
        (item["root"], item["relative_path"]): item
        for item in inventory["items"]
    }
    assert by_path[("data", "demo/topic.yaml")]["protected"] is True
    assert by_path[("exports", "demo/final.mp4")]["protected"] is True
    assert by_path[("output", ".jobs/logs/job_active.log")]["protected"] is True
    cache_item = by_path[("cache", "provider.bin")]
    assert cache_item["eligible"] is True

    service.set_pin(cache_item["item_id"], pinned=True)
    pinned_preview = service.preview({"retention_days": {"cache": 0}})
    assert cache_item["item_id"] not in {
        item["item_id"] for item in pinned_preview["items"]
    }
    service.set_pin(cache_item["item_id"], pinned=False)
    preview = service.preview(
        {
            "retention_days": {"cache": 0, "staged_upload": 0},
            "include_classes": ["cache", "staged_upload"],
        }
    )
    with pytest.raises(ValidationError, match="confirmation"):
        service.cleanup(preview["plan_id"], confirmation="wrong")
    cleaned = service.cleanup(
        preview["plan_id"],
        confirmation=preview["plan_id"],
    )
    assert cleaned["removed_files"] == 2
    assert not cache_file.exists()
    assert not ingest_file.exists()
    assert data_file.is_file()
    assert export_file.is_file()
    assert backup_file.is_file()
    assert active_log.is_file()
