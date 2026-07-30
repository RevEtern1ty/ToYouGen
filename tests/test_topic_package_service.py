import json
import zipfile

import pytest

from core.infrastructure.storage import topic_registry
from core.service import topic_package_service
from exceptions.validation import ValidationError


def write_topic(topic_dir, *, topic="demo", title="Demo", status="approved"):
    topic_dir.mkdir(parents=True, exist_ok=True)
    (topic_dir / "topic.yaml").write_text(
        f"id: {topic}\ntitle: {title}\nstatus: {status}\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text("Demo context.\n", encoding="utf-8")
    (topic_dir / "config.yaml").write_text(
        "pipeline:\n  fail_fast: true\n",
        encoding="utf-8",
    )


def isolate_package_env(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topics_file = tmp_path / "topics.yaml"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(topic_package_service, "DATA_DIR", data_root)
    monkeypatch.setattr(topic_package_service, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(topic_registry, "TOPICS_FILE", topics_file)
    return data_root, output_root, topics_file


def test_export_topic_package_includes_data_and_optional_output(tmp_path, monkeypatch):
    data_root, output_root, _ = isolate_package_env(tmp_path, monkeypatch)
    write_topic(data_root / "demo")
    (output_root / "demo").mkdir(parents=True)
    (output_root / "demo" / "script.txt").write_text("Script\n", encoding="utf-8")

    report = topic_package_service.export_topic_package(
        "demo",
        "exports/demo.zip",
        include_output=True,
    )

    assert report["output_included"] is True
    with zipfile.ZipFile(tmp_path / "exports" / "demo.zip") as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))

    assert manifest["format"] == topic_package_service.PACKAGE_FORMAT
    assert "data/demo/topic.yaml" in names
    assert "data/demo/context.txt" in names
    assert "output/demo/script.txt" in names


def test_import_topic_package_can_rename_topic_and_register_it(tmp_path, monkeypatch):
    data_root, output_root, _ = isolate_package_env(tmp_path, monkeypatch)
    write_topic(data_root / "demo", topic="demo", title="Original", status="ready")
    (output_root / "demo").mkdir(parents=True)
    (output_root / "demo" / "script.txt").write_text("Script\n", encoding="utf-8")
    topic_package_service.export_topic_package(
        "demo",
        "exports/demo.zip",
        include_output=True,
    )

    report = topic_package_service.import_topic_package(
        "exports/demo.zip",
        topic="copy",
    )

    assert report["topic"] == "copy"
    assert (data_root / "copy" / "topic.yaml").read_text(encoding="utf-8").startswith(
        "id: copy\n"
    )
    assert (output_root / "copy" / "script.txt").read_text(encoding="utf-8") == "Script\n"
    topics = topic_registry.list_topics()
    assert topics["copy"].title == "Original"
    assert topics["copy"].status == "ready"


def test_import_topic_package_rejects_existing_target_without_yes(tmp_path, monkeypatch):
    data_root, _, _ = isolate_package_env(tmp_path, monkeypatch)
    write_topic(data_root / "demo", topic="demo")
    topic_package_service.export_topic_package("demo", "exports/demo.zip")
    write_topic(data_root / "copy", topic="copy", title="Keep")

    with pytest.raises(ValidationError, match="use --yes"):
        topic_package_service.import_topic_package(
            "exports/demo.zip",
            topic="copy",
            overwrite=False,
        )

    assert "title: Keep" in (data_root / "copy" / "topic.yaml").read_text(
        encoding="utf-8"
    )


def test_restore_rolls_back_data_when_registry_update_fails(tmp_path, monkeypatch):
    data_root, _, _ = isolate_package_env(tmp_path, monkeypatch)
    write_topic(data_root / "demo", topic="demo", title="Replacement")
    topic_package_service.export_topic_package("demo", "exports/demo.zip")
    write_topic(data_root / "target", topic="target", title="Original")

    def fail_register(*args, **kwargs):
        raise RuntimeError("registry failed")

    monkeypatch.setattr(topic_package_service, "_register_imported_topic", fail_register)

    with pytest.raises(RuntimeError, match="registry failed"):
        topic_package_service.restore_topic_package(
            "exports/demo.zip",
            topic="target",
            overwrite=True,
        )

    assert "title: Original" in (data_root / "target" / "topic.yaml").read_text(
        encoding="utf-8"
    )


def test_import_rejects_zip_slip_member(tmp_path, monkeypatch):
    data_root, _, _ = isolate_package_env(tmp_path, monkeypatch)
    package = tmp_path / "bad.zip"
    manifest = {
        "format": topic_package_service.PACKAGE_FORMAT,
        "version": topic_package_service.PACKAGE_VERSION,
        "topic": "demo",
        "roots": ["data"],
    }
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("data/demo/../../evil.txt", "bad")

    with pytest.raises(ValidationError, match="Unsafe topic package member path"):
        topic_package_service.import_topic_package("bad.zip")

    assert not (data_root / "evil.txt").exists()
