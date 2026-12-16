"""Exercise atomic file replacement and recovery on write failure."""

import json
from pathlib import Path

import pytest

from core.infrastructure.storage import lock_store
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_publish_file,
    atomic_publish_files,
    atomic_write_json,
    atomic_write_text,
)
from core.pipeline.result import PipelineResult


def test_atomic_text_replace_failure_preserves_previous_file(tmp_path, monkeypatch):
    target = tmp_path / "state.txt"
    target.write_text("previous", encoding="utf-8")
    _fail_replace_to(target, monkeypatch)

    with pytest.raises(OSError, match="replace failed"):
        atomic_write_text(target, "replacement")

    assert target.read_text(encoding="utf-8") == "previous"
    assert not list(tmp_path.glob(f".{target.name}.*.tmp"))


def test_atomic_json_serialization_failure_does_not_touch_target(tmp_path):
    target = tmp_path / "state.json"
    target.write_text('{"state": "previous"}', encoding="utf-8")

    with pytest.raises(TypeError):
        atomic_write_json(target, {"unsupported": object()})

    assert json.loads(target.read_text(encoding="utf-8")) == {"state": "previous"}
    assert not list(tmp_path.glob(f".{target.name}.*.tmp"))


def test_atomic_publisher_writer_failure_preserves_previous_artifact(tmp_path):
    target = tmp_path / "script.txt"
    target.write_text("previous", encoding="utf-8")

    def fail_after_partial_write(temp_path):
        temp_path.write_text("partial", encoding="utf-8")
        raise OSError("artifact writer failed")

    with pytest.raises(OSError, match="artifact writer failed"):
        atomic_publish_file(target, fail_after_partial_write)

    assert target.read_text(encoding="utf-8") == "previous"
    assert not list(tmp_path.glob(f".{target.name}.*.tmp"))


def test_atomic_file_group_publish_failure_restores_every_target(
    tmp_path,
    monkeypatch,
):
    claims_path = tmp_path / "claims.json"
    report_path = tmp_path / "script_fact_report.json"
    claims_path.write_text("previous claims", encoding="utf-8")
    report_path.write_text("previous report", encoding="utf-8")
    original_replace = Path.replace

    def fail_report_publication_once(path, destination):
        if (
            Path(destination) == report_path
            and Path(path).name.endswith(".tmp")
        ):
            raise OSError("second publication failed")
        return original_replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail_report_publication_once)

    with pytest.raises(OSError, match="second publication failed"):
        atomic_publish_files(
            {
                claims_path: lambda path: path.write_text(
                    "current claims",
                    encoding="utf-8",
                ),
                report_path: lambda path: path.write_text(
                    "current report",
                    encoding="utf-8",
                ),
            }
        )

    assert claims_path.read_text(encoding="utf-8") == "previous claims"
    assert report_path.read_text(encoding="utf-8") == "previous report"
    assert not list(tmp_path.glob(".*.tmp"))
    assert not list(tmp_path.glob(".backup-*"))


def test_atomic_file_group_replaces_every_target(tmp_path):
    first_path = tmp_path / "first.json"
    second_path = tmp_path / "second.json"
    first_path.write_text("previous first", encoding="utf-8")
    second_path.write_text("previous second", encoding="utf-8")

    published = atomic_publish_files(
        {
            first_path: lambda path: path.write_text("current first", encoding="utf-8"),
            second_path: lambda path: path.write_text(
                "current second",
                encoding="utf-8",
            ),
        }
    )

    assert published == (first_path, second_path)
    assert first_path.read_text(encoding="utf-8") == "current first"
    assert second_path.read_text(encoding="utf-8") == "current second"
    assert not list(tmp_path.glob(".*.tmp"))
    assert not list(tmp_path.glob(".backup-*"))


def test_atomic_directory_builder_failure_preserves_previous_collection(tmp_path):
    target = tmp_path / "images"
    target.mkdir()
    (target / "previous.png").write_bytes(b"previous")

    def fail_after_partial_build(staging_path):
        (staging_path / "partial.png").write_bytes(b"partial")
        raise OSError("collection builder failed")

    with pytest.raises(OSError, match="collection builder failed"):
        atomic_publish_directory(target, fail_after_partial_build)

    assert (target / "previous.png").read_bytes() == b"previous"
    assert not (target / "partial.png").exists()
    assert not list(tmp_path.glob(".publish-*"))
    assert not list(tmp_path.glob(".backup-*"))


def test_atomic_directory_publication_replaces_stale_collection(tmp_path):
    target = tmp_path / "images"
    target.mkdir()
    (target / "stale.png").write_bytes(b"stale")

    def build_replacement(staging_path):
        (staging_path / "current.png").write_bytes(b"current")

    atomic_publish_directory(target, build_replacement)

    assert (target / "current.png").read_bytes() == b"current"
    assert not (target / "stale.png").exists()
    assert not list(tmp_path.glob(".publish-*"))
    assert not list(tmp_path.glob(".backup-*"))


def test_atomic_directory_staging_name_stays_short(tmp_path):
    target = tmp_path / ("long-export-name-" * 8)
    observed: list[str] = []

    def build(staging_path):
        observed.append(staging_path.name)
        (staging_path / "manifest.json").write_text("{}", encoding="utf-8")

    atomic_publish_directory(target, build)

    assert observed
    assert observed[0].startswith(".publish-")
    assert len(observed[0]) <= 24


def test_lock_replace_failure_preserves_valid_previous_document(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)
    lock_store.save_locks("demo", lock_store.default_locks())
    lock_path = output_root / "demo" / lock_store.LOCKS_FILE_NAME
    previous = lock_path.read_text(encoding="utf-8")
    _fail_replace_to(lock_path, monkeypatch)

    with pytest.raises(OSError, match="replace failed"):
        lock_store.lock_step("demo", "fact_check")

    assert lock_path.read_text(encoding="utf-8") == previous
    assert lock_store.load_locks("demo")["steps"] == []


def test_pipeline_result_replace_failure_preserves_previous_result(
    tmp_path,
    monkeypatch,
):
    target = tmp_path / "pipeline_result.json"
    target.write_text('{"outcome": "previous"}', encoding="utf-8")
    _fail_replace_to(target, monkeypatch)
    result = PipelineResult(topic="demo", mode="MOCK", outcome="succeeded")

    with pytest.raises(OSError, match="replace failed"):
        result.save(tmp_path)

    assert json.loads(target.read_text(encoding="utf-8")) == {
        "outcome": "previous"
    }
    assert not list(tmp_path.glob(f".{target.name}.*.tmp"))


def _fail_replace_to(target: Path, monkeypatch) -> None:
    original_replace = Path.replace

    def fail_selected_replace(path, destination):
        if Path(destination) == target:
            raise OSError("replace failed")
        return original_replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail_selected_replace)
