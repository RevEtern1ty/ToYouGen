"""Read eligible evidence from the project source files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.source_store import SourceStore
from core.production.content.script_fact_check.models import Evidence

MAX_SNIPPET_CHARS = 700


def load_local_sources(
    topic: str,
    artifacts: dict | None = None,
    *,
    data_dir: Path | None = None,
    output_dir: Path | None = None,
    include_output_facts: bool = True,
) -> list[Evidence]:
    """
    Load local offline evidence sources for a topic.
    """

    artifacts = artifacts or {}
    data_root = Path(data_dir) if data_dir is not None else DATA_DIR
    output_root = Path(output_dir) if output_dir is not None else OUTPUT_DIR
    evidence: list[Evidence] = []

    facts_path = (
        _artifact_path(artifacts.get("facts_path"))
        or output_root / topic / "facts.yaml"
    )
    if include_output_facts and facts_path.exists() and facts_path.is_file():
        evidence.extend(_load_facts_yaml(facts_path))

    context_path = data_root / topic / "context.txt"
    if context_path.exists() and context_path.is_file():
        evidence.extend(
            _load_text_file(
                context_path,
                source_type="context",
                source_id_prefix="context",
                title_prefix="context.txt",
            )
        )

    sources_dir = data_root / topic / "sources"
    if sources_dir.exists() and sources_dir.is_dir():
        source_store = SourceStore(data_root)
        for record in source_store.list(topic):
            if not record.enabled:
                continue
            text = source_store.content(topic, record)
            evidence.extend(
                _load_managed_source(
                    text,
                    record=record,
                    path=sources_dir / record.content_path,
                )
            )

        source_paths = sorted(
            [
                path
                for pattern in ("*.txt", "*.md")
                for path in sources_dir.glob(pattern)
                if path.is_file()
            ],
            key=lambda path: path.name.lower(),
        )

        for source_path in source_paths:
            evidence.extend(
                _load_text_file(
                    source_path,
                    source_type="manual_source",
                    source_id_prefix=f"manual_source:{source_path.name}",
                    title_prefix=source_path.name,
                )
            )

    return evidence


def _load_managed_source(text: str, *, record: Any, path: Path) -> list[Evidence]:
    evidence = []
    for index, chunk in enumerate(_split_text_source(text), start=1):
        evidence.append(
            Evidence(
                source_id=record.source_id,
                source_type=record.source_type,
                title=record.title,
                path=str(path),
                snippet=_shorten(chunk),
                score=0.0,
                source_date=record.source_date,
                author=record.author,
                url=record.url,
                trust=record.trust,
                chunk_index=index,
            )
        )
    return evidence


def _artifact_path(value: Any) -> Path | None:
    if not value:
        return None
    return Path(value)


def _load_facts_yaml(path: Path) -> list[Evidence]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []

    snippets: list[str]
    try:
        data = yaml.safe_load(text)
        snippets = _facts_to_snippets(data)
    except yaml.YAMLError:
        snippets = [_shorten(text)]

    if not snippets and text.strip():
        snippets = [_shorten(text)]

    evidence = []
    for index, snippet in enumerate(snippets, start=1):
        evidence.append(
            Evidence(
                source_id=f"facts_yaml:{index}",
                source_type="facts_yaml",
                title=f"facts.yaml #{index}",
                path=str(path),
                snippet=_shorten(snippet),
                score=0.0,
            )
        )

    return evidence


def _facts_to_snippets(value: Any) -> list[str]:
    snippets: list[str] = []

    if isinstance(value, list):
        for item in value:
            snippets.extend(_facts_to_snippets(item))
        return snippets

    if isinstance(value, dict):
        text = value.get("text")
        if isinstance(text, str) and text.strip():
            return [text.strip()]

        for key, item in value.items():
            if isinstance(item, (str, int, float, bool)):
                snippets.append(f"{key}: {item}")
            elif isinstance(item, (list, dict)):
                snippets.extend(_facts_to_snippets(item))
        return snippets

    if isinstance(value, str) and value.strip():
        return [value.strip()]

    return snippets


def _load_text_file(
    path: Path,
    *,
    source_type: str,
    source_id_prefix: str,
    title_prefix: str,
) -> list[Evidence]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []

    chunks = _split_text_source(text)
    evidence = []

    for index, chunk in enumerate(chunks, start=1):
        evidence.append(
            Evidence(
                source_id=f"{source_id_prefix}:{index}",
                source_type=source_type,
                title=f"{title_prefix} #{index}",
                path=str(path),
                snippet=_shorten(chunk),
                score=0.0,
            )
        )

    return evidence


def _split_text_source(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    paragraphs = [
        rejoined
        for part in normalized.split("\n\n")
        if (rejoined := " ".join(line.strip() for line in part.splitlines()).strip())
    ]

    chunks: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= MAX_SNIPPET_CHARS:
            chunks.append(paragraph)
            continue

        chunks.extend(_split_long_text(paragraph))

    return chunks


def _split_long_text(text: str) -> list[str]:
    chunks = []
    words = text.split()
    current: list[str] = []
    current_len = 0

    for word in words:
        projected = current_len + len(word) + (1 if current else 0)
        if current and projected > MAX_SNIPPET_CHARS:
            chunks.append(" ".join(current))
            current = [word]
            current_len = len(word)
            continue

        current.append(word)
        current_len = projected

    if current:
        chunks.append(" ".join(current))

    return chunks


def _shorten(text: str) -> str:
    snippet = " ".join((text or "").split())
    if len(snippet) <= MAX_SNIPPET_CHARS:
        return snippet
    return snippet[: MAX_SNIPPET_CHARS - 3].rstrip() + "..."
