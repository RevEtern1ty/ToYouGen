"""Verify installation state, migration and release compatibility."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

from core.application.operator import (
    OperatorLogService,
    OperatorSettingsService,
    ReleaseService,
)
from core.infrastructure.logging.logger import redact_sensitive_text
from core.infrastructure.storage.generation_job_store import GenerationJobStore
from core.infrastructure.storage.atomic import atomic_write_json
from core.version import APP_DATA_SCHEMA_VERSION, APP_VERSION
from exceptions.validation import ValidationError


def _settings(root: Path) -> OperatorSettingsService:
    return OperatorSettingsService(
        base_dir=root,
        settings_path=root / "config" / "settings.json",
        secrets_path=root / "secrets" / "secrets.json",
    )


def test_managed_runtime_separates_mutable_data_from_source(tmp_path: Path) -> None:
    runtime = (tmp_path / "runtime root with spaces").resolve()
    environment = dict(os.environ)
    environment["TOYOUGEN_RUNTIME_ROOT"] = str(runtime)
    script = """
import json
from core.application.operator import OperatorSettingsService
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, TOPICS_FILE
s = OperatorSettingsService()
print(json.dumps({
    "data": str(DATA_DIR),
    "output": str(OUTPUT_DIR),
    "topics": str(TOPICS_FILE),
    "settings": str(s.settings_path),
    "secrets": str(s.secrets_path),
    "defaults": s.get_settings()["settings"],
}))
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(completed.stdout)

    assert Path(result["data"]) == runtime / "projects"
    assert Path(result["output"]) == runtime / "outputs"
    assert Path(result["topics"]) == runtime / "projects" / "topics.yaml"
    assert Path(result["settings"]) == runtime / "config" / "settings.json"
    assert Path(result["secrets"]) == runtime / "secrets" / "secrets.json"
    assert result["defaults"]["data_dir"] == "projects"
    assert result["defaults"]["output_dir"] == "outputs"


def test_release_migration_is_idempotent_and_marks_legacy_projects(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    project = tmp_path / "data" / "demo"
    project.mkdir(parents=True)
    topic_path = project / "topic.yaml"
    topic_path.write_text(
        yaml.safe_dump({"id": "demo", "title": "Demo", "status": "draft"}),
        encoding="utf-8",
    )
    service = ReleaseService(
        settings,
        schema_path=tmp_path / "runtime" / "schema.json",
    )

    assert service.inspect()["status"] == "MIGRATION_REQUIRED"
    first = service.migrate()
    second = service.migrate()

    assert first["changed_projects"] == ["demo"]
    assert second["changed_projects"] == []
    assert service.inspect()["status"] == "COMPATIBLE"
    assert yaml.safe_load(topic_path.read_text(encoding="utf-8"))[
        "schema_version"
    ] == APP_DATA_SCHEMA_VERSION
    marker = json.loads(service.schema_path.read_text(encoding="utf-8"))
    assert marker["application_version"] == APP_VERSION


@pytest.mark.parametrize("location", ["runtime", "project"])
def test_release_refuses_newer_data_schema(tmp_path: Path, location: str) -> None:
    settings = _settings(tmp_path)
    schema_path = tmp_path / "runtime" / "schema.json"
    if location == "runtime":
        atomic_write_json(
            schema_path,
            {"schema_version": APP_DATA_SCHEMA_VERSION + 1},
        )
    else:
        project = tmp_path / "data" / "demo"
        project.mkdir(parents=True)
        (project / "topic.yaml").write_text(
            yaml.safe_dump(
                {
                    "schema_version": APP_DATA_SCHEMA_VERSION + 1,
                    "id": "demo",
                    "title": "Demo",
                    "status": "draft",
                }
            ),
            encoding="utf-8",
        )
    service = ReleaseService(settings, schema_path=schema_path)

    with pytest.raises(ValidationError, match="newer ToYouGen release"):
        service.ensure_compatible()


def test_recent_logs_and_support_bundle_are_bounded_and_redacted(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    app_log = tmp_path / "output" / ".toyougen" / "logs" / "app.log"
    job_log = tmp_path / "output" / ".jobs" / "logs" / "job-1.log"
    app_log.parent.mkdir(parents=True)
    job_log.parent.mkdir(parents=True)
    app_log.write_text("api_key=private-value\nnormal line\n", encoding="utf-8")
    job_log.write_text(
        "Authorization: Bearer private-token-value\njob complete\n",
        encoding="utf-8",
    )
    service = OperatorLogService(settings)

    recent = service.recent()
    bundle = service.export_support_bundle()

    serialized = json.dumps(recent)
    assert "private-value" not in serialized
    assert "private-token-value" not in serialized
    assert "[REDACTED]" in serialized
    with zipfile.ZipFile(bundle["path"], "r") as archive:
        exported = "\n".join(
            archive.read(name).decode("utf-8") for name in archive.namelist()
        )
    assert "private-value" not in exported
    assert "private-token-value" not in exported
    assert bundle["contains_secrets"] is False
    assert redact_sensitive_text("Bearer token-value") == "Bearer [REDACTED]"

    job_store = GenerationJobStore(tmp_path / "outputs")
    persisted = job_store.append_log("job-safe", "api_key=never-persist-this")
    assert "never-persist-this" not in persisted.read_text(encoding="utf-8")


def test_support_bundle_options_exclude_project_material_and_anonymize_paths(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    service = OperatorLogService(settings)
    private_path = str(Path.home() / "AppData" / "Local" / "ToYouGen")
    bundle = service.export_support_bundle(
        include_diagnostics=True,
        include_logs=False,
        anonymize_paths=True,
        diagnostics={
            "python": private_path,
            "api_key": "must-never-appear",
            "message": "Authorization: Bearer private-support-token",
        },
    )

    with zipfile.ZipFile(bundle["path"], "r") as archive:
        names = set(archive.namelist())
        exported = "\n".join(
            archive.read(name).decode("utf-8") for name in names
        )

    assert names == {"manifest.json", "diagnostics.json"}
    assert "must-never-appear" not in exported
    assert "private-support-token" not in exported
    assert private_path not in exported
    assert "%USERPROFILE%" in exported
    assert bundle["excluded"] == {
        "api_keys": True,
        "project_source_content": True,
        "generated_scripts": True,
        "provider_raw_responses": True,
        "audio_video_assets": True,
    }
