"""Exercise runtime settings, recovery, backups and operator diagnostics."""

from __future__ import annotations

import json
import os
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.application.operator import backup_service as backup_module
from core.application.operator import diagnostics_service as diagnostics_module
from core.application.operator import (
    BackupService,
    DiagnosticsService,
    OperatorSettingsService,
    RecoveryService,
)
from core.application.projects import ProjectService
from core.application.topic.topic_initializer import init_topic
from core.infrastructure.storage.topic_registry import (
    load_registry,
    remove_topic,
    save_registry,
)
from core.infrastructure.storage.path_policy import make_parents
from core.infrastructure.storage.paths import filesystem_path, is_link_like
from exceptions.validation import ValidationError


def _settings(tmp_path: Path) -> OperatorSettingsService:
    return OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "data" / ".toyougen" / "settings.json",
        secrets_path=tmp_path / "data" / ".toyougen" / "secrets.json",
    )


def test_operator_settings_validate_paths_and_redact_secrets(tmp_path: Path) -> None:
    service = _settings(tmp_path)
    saved = service.update_settings(
        {
            "text_provider": "local_http",
            "text_model": "local-model",
            "text_endpoint": "http://127.0.0.1:11434/generate",
            "application_port": 8877,
            "portable_secret_store_consent": os.name != "nt",
            "secrets": {
                "text_api_key": "private-text-key",
                "tts_api_key": "private-tts-key",
            },
        }
    )

    assert saved["initialized"] is True
    assert saved["settings"]["text_provider"] == "local_http"
    assert saved["secret_status"] == {
        "text_api_key": True,
        "tts_api_key": True,
    }
    serialized = json.dumps(saved, sort_keys=True)
    assert "private-text-key" not in serialized
    assert "private-tts-key" not in serialized
    assert service.reveal_secret("text_api_key") == "private-text-key"

    with pytest.raises(ValidationError, match="repository root"):
        service.update_settings({"backup_dir": str(tmp_path.parent)})
    with pytest.raises(ValidationError, match="HTTP"):
        service.update_settings({"text_endpoint": "file:///tmp/model"})
    with pytest.raises(ValidationError, match="between"):
        service.update_settings({"application_port": 80})
    with pytest.raises(ValidationError, match="unknown fields"):
        service.update_settings(
            {
                "application_port": 9999,
                "secrets": {"unexpected": "value"},
            }
        )
    assert service.get_settings()["settings"]["application_port"] == 8877


def test_operator_settings_open_only_backend_known_folders(tmp_path: Path) -> None:
    service = _settings(tmp_path)
    opened: list[str] = []

    result = service.open_known_folder("exports", opener=opened.append)

    assert result["status"] == "OPENED"
    assert Path(result["path"]).resolve().is_relative_to(tmp_path.resolve())
    assert opened == [result["path"]]
    assert Path(result["path"]).is_dir()
    assert set(service.known_folders()) == {
        "projects",
        "outputs",
        "exports",
        "backups",
        "logs",
    }
    with pytest.raises(ValidationError, match="unknown managed folder"):
        service.open_known_folder("C:/Windows", opener=opened.append)


def test_first_run_diagnostics_are_actionable_and_secret_safe(
    tmp_path: Path,
) -> None:
    service = _settings(tmp_path)
    save_registry({}, tmp_path / "topics.yaml")
    service.update_settings(
        {
            "ffmpeg_path": "definitely-missing-ffmpeg",
            "tts_provider": "not_configured",
            "portable_secret_store_consent": os.name != "nt",
            "secrets": {"text_api_key": "must-not-leak"},
        }
    )

    result = DiagnosticsService(service).run()

    assert result["status"] == "READY_WITH_WARNINGS"
    assert len(result["checks"]) == 13
    assert all(
        {"key", "label", "status", "message", "action"} <= set(check)
        for check in result["checks"]
    )
    assert "must-not-leak" not in json.dumps(result)
    assert {
        "python",
        "dependencies",
        "data_dir",
        "output_dir",
        "export_dir",
        "backup_dir",
        "path_budget",
        "ffmpeg",
        "text_provider",
        "tts_provider",
        "application_port",
        "registry",
        "release_compatibility",
    } == {check["key"] for check in result["checks"]}


def test_doctor_recognizes_its_own_active_port(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = _settings(tmp_path)
    save_registry({}, tmp_path / "topics.yaml")
    service.update_settings({"application_port": 8873})
    monkeypatch.setenv("TOYOUGEN_ACTIVE_PORT", "8873")

    result = DiagnosticsService(service).run()
    port = next(
        check for check in result["checks"] if check["key"] == "application_port"
    )

    assert result["active_port"] == 8873
    assert port["status"] == "PASS"
    assert "this ToYouGen instance" in port["message"]


def test_explicit_media_tool_browse_validates_and_saves_both_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = _settings(tmp_path)
    ffmpeg = tmp_path / "tools" / "ffmpeg.exe"
    ffprobe = tmp_path / "tools" / "ffprobe.exe"
    ffmpeg.parent.mkdir(parents=True)
    ffmpeg.write_bytes(b"fixture")
    ffprobe.write_bytes(b"fixture")

    class _Resolver:
        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs

        def resolve(self):
            return SimpleNamespace(
                ready=True,
                error=None,
                ffmpeg_path=str(ffmpeg.resolve()),
                ffprobe_path=str(ffprobe.resolve()),
                to_dict=lambda: {
                    "status": "READY",
                    "ffmpeg_path": str(ffmpeg.resolve()),
                    "ffprobe_path": str(ffprobe.resolve()),
                },
            )

    monkeypatch.setattr(diagnostics_module, "MediaToolResolver", _Resolver)

    result = DiagnosticsService(service).browse_media_tools(
        selector=lambda: str(ffmpeg)
    )
    settings = service.get_settings()["settings"]

    assert result["saved"] is True
    assert settings["ffmpeg_path"] == str(ffmpeg.resolve())
    assert settings["ffprobe_path"] == str(ffprobe.resolve())


def test_backup_restore_checksums_conflicts_and_path_traversal(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_dir = init_topic(
        "backup_demo",
        title="Backup Demo",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    (topic_dir / "context.txt").write_text("verified context\n", encoding="utf-8")
    media = output_dir / "backup_demo" / "text_factory" / "manual_assets"
    media.mkdir(parents=True)
    (media / "representative.bin").write_bytes(b"asset-bytes")

    backups = BackupService(settings, topics_file=topics_file)
    created = backups.create_project_backup("backup_demo")
    inspected = backups.inspect_backup(created["backup_id"])

    assert inspected["checksum_verified"] is True
    assert inspected["file_count"] >= 4
    rehearsal = backups.rehearse_restore(created["backup_id"])
    assert rehearsal["status"] == "PASSED"
    assert rehearsal["runtime_modified"] is False
    restored = backups.restore_project(
        created["backup_id"],
        target_topic_id="backup_demo_copy",
    )
    assert restored["duplicate"] is True
    assert (
        data_dir / "backup_demo_copy" / "context.txt"
    ).read_text(encoding="utf-8") == "verified context\n"
    assert restored["generated_state_reset"] is True
    assert not (output_dir / "backup_demo_copy").exists()
    assert load_registry(topics_file)["backup_demo_copy"]["title"].endswith(
        "(copy)"
    )

    with pytest.raises(ValidationError, match="already exists"):
        backups.restore_project(created["backup_id"])

    backup_root = tmp_path / "backups"
    corrupt = backup_root / "corrupt.tygbackup"
    corrupt.write_bytes(b"not-a-zip")
    with pytest.raises(ValidationError, match="corrupt"):
        backups.inspect_backup(corrupt.name)

    traversal = backup_root / "traversal.tygbackup"
    with zipfile.ZipFile(traversal, "w") as archive:
        archive.writestr("../escape.txt", "unsafe")
        archive.writestr("manifest.json", "{}")
    with pytest.raises(ValidationError, match="unsafe backup member"):
        backups.inspect_backup(traversal.name)
    assert not (tmp_path / "escape.txt").exists()


def test_backup_rehearsal_supports_deep_product_paths(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    topic_id = "deep_backup"
    init_topic(
        topic_id,
        title="Deep Backup",
        data_dir=tmp_path / "data",
        topics_file=topics_file,
    )
    artifact = (
        tmp_path
        / "output"
        / topic_id
        / "repurpose"
        / "v1"
        / "products"
        / "product_revision_with_a_deliberately_deep_identifier"
        / "renders"
        / "render_revision_with_a_deliberately_deep_identifier"
        / "customer_files"
        / "individual-cards"
        / "fact-card-01.png"
    )
    make_parents(artifact.parent)
    filesystem_path(artifact).write_bytes(b"deep product artifact")

    backups = BackupService(settings, topics_file=topics_file)
    created = backups.create_project_backup(topic_id)
    rehearsal = backups.rehearse_restore(created["backup_id"])

    assert rehearsal["status"] == "PASSED"
    assert rehearsal["checksum_verified"] is True
    assert rehearsal["runtime_modified"] is False


def test_backup_streams_media_and_rejects_unsafe_archive_limits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    init_topic(
        "streaming_backup",
        title="Streaming Backup",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    media = output_dir / "streaming_backup" / "render" / "video.mp4"
    media.parent.mkdir(parents=True)
    media.write_bytes(b"media-block" * 300_000)
    original_read_bytes = Path.read_bytes

    def reject_whole_file_read(path: Path) -> bytes:
        if path == media:
            raise AssertionError("backup must stream large media")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", reject_whole_file_read)
    backups = BackupService(settings, topics_file=topics_file)
    created = backups.create_project_backup("streaming_backup")
    assert created["checksum_verified"] is True
    assert created["uncompressed_size_bytes"] >= media.stat().st_size
    restored = backups.restore_project(
        created["backup_id"],
        target_topic_id="streaming_backup_copy",
    )
    assert restored["duplicate"] is True

    limited = tmp_path / "backups" / "limited.tygbackup"
    payload = b"too large for patched test limit"
    manifest = {
        "schema_version": 1,
        "backup_type": "project",
        "created_at": "2026-08-01T00:00:00Z",
        "include_exports": False,
        "projects": [
            {
                "topic_id": "streaming_backup",
                "registry_entry": {
                    "title": "Streaming Backup",
                    "status": "draft",
                },
            }
        ],
        "files": [
            {
                "path": "projects/streaming_backup/data/payload.bin",
                "size_bytes": len(payload),
                "sha256": backup_module._sha256_bytes(payload),
            }
        ],
    }
    with zipfile.ZipFile(limited, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(manifest["files"][0]["path"], payload)
        archive.writestr("manifest.json", json.dumps(manifest))
    monkeypatch.setattr(backup_module, "MAX_BACKUP_MEMBER_BYTES", 8)
    with pytest.raises(ValidationError, match="too large|member limit"):
        backups.inspect_backup(limited.name)


def test_recovery_inspection_repair_detach_and_registry_rebuild(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    exports_dir = tmp_path / "exports"
    init_topic(
        "orphan_data",
        title="Orphan Data",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    remove_topic("orphan_data", topics_file)
    save_registry(
        {
            "ghost": {
                "title": "Ghost",
                "status": "draft",
            }
        },
        topics_file,
    )
    (output_dir / "orphan_output").mkdir(parents=True)
    jobs = output_dir / ".jobs"
    jobs.mkdir(parents=True)
    (jobs / "broken.json").write_text("{", encoding="utf-8")
    lock_path = output_dir / "orphan_data" / ".locks.json"
    lock_path.parent.mkdir(parents=True)
    lock_path.write_text(
        json.dumps({"topic": True, "steps": [], "artifacts": []}),
        encoding="utf-8",
    )
    stale_time = time.time() - (25 * 60 * 60)
    os.utime(lock_path, (stale_time, stale_time))
    approval = (
        output_dir
        / "orphan_data"
        / "text_factory"
        / "artifacts"
        / "outline"
        / "approved.json"
    )
    approval.parent.mkdir(parents=True)
    approval.write_text(
        json.dumps({"approved_revision_id": "rev_missing"}),
        encoding="utf-8",
    )
    incomplete = exports_dir / "orphan_data" / "export_incomplete"
    incomplete.mkdir(parents=True)

    recovery = RecoveryService(settings, topics_file=topics_file)
    inspected = recovery.inspect()
    issue_types = {issue["type"] for issue in inspected["issues"]}
    assert {
        "registry_missing_data",
        "data_unregistered",
        "output_without_data",
        "corrupt_job",
        "stale_lock",
        "missing_approved_revision",
        "incomplete_export",
    } <= issue_types
    assert all(issue["reversible"] for issue in inspected["issues"])

    incomplete_issue = next(
        issue
        for issue in inspected["issues"]
        if issue["type"] == "incomplete_export"
    )
    archived_issue = recovery.archive_issue(incomplete_issue["issue_id"])
    assert not incomplete.exists()
    recovery.restore_recovery_move(
        archived_issue["recovery_move"]["move_id"]
    )
    assert incomplete.is_dir()

    unregistered = next(
        issue
        for issue in inspected["issues"]
        if issue["type"] == "data_unregistered"
    )
    recovery.repair(unregistered["issue_id"])
    assert "orphan_data" in load_registry(topics_file)
    detached = recovery.detach("ghost")
    assert detached["detached"] is True
    assert "ghost" not in load_registry(topics_file)
    restored_detach = recovery.restore_recovery_move(
        detached["recovery_move"]["move_id"]
    )
    assert restored_detach["restored_registry_entry"] is True
    assert "ghost" in load_registry(topics_file)

    topics_file.write_text("not: [valid", encoding="utf-8")
    assert recovery.inspect()["registry_error"]
    rebuilt = recovery.rebuild_registry()
    assert rebuilt["registered"] == ["orphan_data"]
    assert load_registry(topics_file)["orphan_data"]["title"] == "Orphan Data"


def test_project_rename_duplicate_archive_and_unarchive(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    init_topic(
        "daily_demo",
        title="Daily Demo",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    (output_dir / "daily_demo").mkdir(parents=True)
    (output_dir / "daily_demo" / "revision.txt").write_text(
        "revision",
        encoding="utf-8",
    )
    projects = ProjectService(
        data_dir=data_dir,
        output_dir=output_dir,
        exports_dir=tmp_path / "exports",
        topics_file=topics_file,
    )
    renamed = projects.rename_project("daily_demo", title="Renamed Daily Demo")
    assert renamed["title"] == "Renamed Daily Demo"
    duplicated = projects.duplicate_project(
        "daily_demo",
        new_topic_id="daily_demo_copy",
        title="Daily Demo Copy",
    )
    assert duplicated["topic_id"] == "daily_demo_copy"
    assert not (output_dir / "daily_demo_copy").exists()
    assert yaml_topic_id(data_dir / "daily_demo_copy" / "topic.yaml") == (
        "daily_demo_copy"
    )

    recovery = RecoveryService(settings, topics_file=topics_file)
    archived = recovery.archive("daily_demo_copy")
    assert archived["reversible_action"] == "unarchive"
    assert load_registry(topics_file)["daily_demo_copy"]["status"] == "archived"
    recovery.unarchive("daily_demo_copy")
    assert load_registry(topics_file)["daily_demo_copy"]["status"] == "draft"
    deleted = recovery.delete_safely(
        "daily_demo_copy",
        confirmation="daily_demo_copy",
    )
    assert not (data_dir / "daily_demo_copy").exists()
    assert "daily_demo_copy" not in load_registry(topics_file)
    move_manifest_path = recovery._move_manifest_path(deleted["move_id"])
    move_manifest = json.loads(move_manifest_path.read_text(encoding="utf-8"))
    original_stored_path = move_manifest["paths"][0]["stored_path"]
    move_manifest["paths"][0]["stored_path"] = str(tmp_path / "outside")
    move_manifest_path.write_text(
        json.dumps(move_manifest),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="escapes the recovery root"):
        recovery.restore_recovery_move(deleted["move_id"])
    move_manifest["paths"][0]["stored_path"] = original_stored_path
    move_manifest_path.write_text(
        json.dumps(move_manifest),
        encoding="utf-8",
    )
    restored = recovery.restore_recovery_move(deleted["move_id"])
    assert restored["restored_registry_entry"] is True
    assert (data_dir / "daily_demo_copy").is_dir()
    assert "daily_demo_copy" in load_registry(topics_file)


@pytest.mark.parametrize("link_method", ["is_symlink", "is_junction"])
def test_project_duplicate_refuses_symbolic_links_and_junctions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    link_method: str,
) -> None:
    topics_file = tmp_path / "topics.yaml"
    data_dir = tmp_path / "data"
    init_topic(
        "linked_demo",
        title="Linked Demo",
        data_dir=data_dir,
        topics_file=topics_file,
    )
    suspected_link = data_dir / "linked_demo" / "external.txt"
    suspected_link.write_text("must not be copied", encoding="utf-8")
    original_link_check = getattr(Path, link_method, None)

    def report_injected_link(path: Path) -> bool:
        return path == suspected_link or bool(
            original_link_check and original_link_check(path)
        )

    monkeypatch.setattr(
        Path,
        link_method,
        report_injected_link,
        raising=False,
    )
    projects = ProjectService(
        data_dir=data_dir,
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
        topics_file=topics_file,
    )

    with pytest.raises(ValidationError, match="refuses symbolic links"):
        projects.duplicate_project(
            "linked_demo",
            new_topic_id="linked_demo_copy",
            title="Linked Demo Copy",
        )

    assert not (data_dir / "linked_demo_copy").exists()
    assert "linked_demo_copy" not in load_registry(topics_file)


def test_link_like_detects_windows_reparse_points_without_is_junction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "reparse-point"
    target.mkdir()
    original_lstat = Path.lstat

    monkeypatch.setattr(Path, "is_symlink", lambda path: False)
    monkeypatch.setattr(Path, "is_junction", lambda path: False, raising=False)
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda path: (
            SimpleNamespace(st_file_attributes=0x400)
            if path == target
            else original_lstat(path)
        ),
    )

    assert is_link_like(target) is True


def test_windows_launcher_and_frontend_recovery_contracts() -> None:
    setup = Path("setup_toyougen.ps1").read_text(encoding="utf-8")
    start = Path("start_toyougen.ps1").read_text(encoding="utf-8")
    stop = Path("stop_toyougen.ps1").read_text(encoding="utf-8")
    doctor = Path("doctor_toyougen.ps1").read_text(encoding="utf-8")
    index = Path("ui/frontend/index.html").read_text(encoding="utf-8")
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    english = Path("ui/frontend/i18n/en.json").read_text(encoding="utf-8")

    assert "-m venv" in setup
    assert "requirements.txt" in setup
    assert "server.json" in start
    assert "TcpListener" in start
    assert "/api/operator/health" in start
    assert "Start-Process" in start
    assert "-WindowStyle Hidden" in start
    assert "already running" in start
    assert "/api/operator/shutdown" in stop
    assert "ui.operator_cli doctor" in doctor
    assert "recovery-dialog" in index
    assert "scheduleAutosave()" in app
    assert "localStorage.setItem" in app
    assert "attempt <= 3" in app
    assert 'error.status === 409' in app
    assert 'button.setAttribute("aria-busy", "true")' in app
    assert '"archive-issue"' in app
    assert '"run-migration"' in app
    assert "renderDoctor" in views
    assert 't("doctor.first_run.eyebrow")' in views
    assert "Guided setup" in english
    assert "renderBackups" in views
    assert "renderAppSettings" in views


def test_recovery_understands_repurpose_export_layout_and_targets_leaf(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    topics_file = tmp_path / "topics.yaml"
    init_topic(
        "repurpose_project",
        title="Repurpose Project",
        data_dir=tmp_path / "data",
        topics_file=topics_file,
    )
    repurpose_root = tmp_path / "exports" / "repurpose_project" / "repurpose"
    healthy = repurpose_root / "product_healthy" / "export_healthy"
    manifest = healthy / "internal" / "export_manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    incomplete = repurpose_root / "product_incomplete" / "export_incomplete"
    incomplete.mkdir(parents=True)

    recovery = RecoveryService(settings, topics_file=topics_file)
    issues = [
        issue
        for issue in recovery.inspect()["issues"]
        if issue["type"] == "incomplete_export"
    ]

    assert len(issues) == 1
    assert Path(issues[0]["path"]) == incomplete
    assert "product_incomplete/export_incomplete" in issues[0]["message"]
    archived = recovery.archive_issue(issues[0]["issue_id"])
    assert not incomplete.exists()
    assert manifest.is_file()
    assert repurpose_root.is_dir()
    recovery.restore_recovery_move(archived["recovery_move"]["move_id"])
    assert incomplete.is_dir()


def yaml_topic_id(path: Path) -> str:
    import yaml

    return str(yaml.safe_load(path.read_text(encoding="utf-8"))["id"])
