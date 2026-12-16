"""Exercise source registration, validation and evidence retrieval."""

import json

import pytest

from core.application.sources import SourceService
from core.production.content.script_fact_check.local_source_loader import (
    load_local_sources,
)
from exceptions.validation import ValidationError


def test_sources_persist_metadata_dedupe_and_enabled_evidence(tmp_path):
    data_dir = tmp_path / "data"
    topic_dir = data_dir / "demo"
    topic_dir.mkdir(parents=True)
    service = SourceService(data_dir=data_dir)

    primary = service.add_paste(
        "demo",
        title="Primary source",
        content="Mars has two moons: Phobos and Deimos.",
        source_date="2026-01-02",
        author="Research team",
        url="https://example.test/mars",
        notes="Reviewed locally.",
        trust="high",
        enabled=True,
    )
    markdown = service.import_file(
        "demo",
        filename="reference.md",
        content="# Reference\r\n\r\nVenus has no natural satellites.".encode(),
        title="Reference notes",
        trust="medium",
    )

    assert primary["source_id"].startswith("source_")
    assert primary["source_type"] == "paste"
    assert len(primary["checksum"]) == 64
    assert markdown["source_type"] == "markdown"
    assert service.get_source("demo", markdown["source_id"])["content"] == (
        "# Reference\n\nVenus has no natural satellites.\n"
    )
    index = json.loads(
        (topic_dir / "sources" / "index.json").read_text(encoding="utf-8")
    )
    assert len(index["sources"]) == 2
    assert "Mars has two moons" not in json.dumps(index)

    with pytest.raises(ValidationError, match="duplicate source content"):
        service.add_paste(
            "demo",
            title="Duplicate",
            content="Mars has two moons: Phobos and Deimos.\n",
        )

    service.update_source(
        "demo",
        primary["source_id"],
        {"enabled": False, "notes": "Temporarily excluded."},
    )
    evidence = load_local_sources(
        "demo",
        data_dir=data_dir,
        output_dir=tmp_path / "output",
    )

    assert {item.source_id for item in evidence} == {markdown["source_id"]}
    assert evidence[0].trust == "medium"
    assert evidence[0].chunk_index == 1
    assert evidence[0].to_dict()["source_excerpt"] == evidence[0].snippet


def test_source_import_rejects_unsafe_or_non_utf8_input(tmp_path):
    data_dir = tmp_path / "data"
    (data_dir / "demo").mkdir(parents=True)
    service = SourceService(data_dir=data_dir)

    with pytest.raises(ValidationError, match="must not contain a path"):
        service.import_file(
            "demo",
            filename="../escape.md",
            content=b"content",
        )
    with pytest.raises(ValidationError, match="must use UTF-8"):
        service.import_file(
            "demo",
            filename="bad.txt",
            content=b"\xff\xfe",
        )
    with pytest.raises(ValidationError, match="valid HTTP"):
        service.add_paste(
            "demo",
            title="Bad URL",
            content="Evidence.",
            url="file:///private/source.txt",
        )


def test_pdf_import_is_actionable_when_optional_dependency_is_unavailable(
    tmp_path,
    monkeypatch,
):
    data_dir = tmp_path / "data"
    (data_dir / "demo").mkdir(parents=True)
    service = SourceService(data_dir=data_dir)

    import builtins

    original_import = builtins.__import__

    def reject_pypdf(name, *args, **kwargs):
        if name == "pypdf":
            raise ImportError("disabled for test")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", reject_pypdf)

    with pytest.raises(ValidationError, match="optional pypdf dependency"):
        service.import_file(
            "demo",
            filename="source.pdf",
            content=b"%PDF-1.4\n",
        )
