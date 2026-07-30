from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    get_text_generation_dir,
    load_selected_outline,
)
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    log(f"[TEXT] Generating outline | Topic={topic} | Mock={mock}")

    _validate_topic(topic)
    artifacts = artifacts or {}
    context = context or {}

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
    )
    service.generate_outline(
        topic=topic,
        context_text=_read_topic_context(topic),
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    outline = load_selected_outline(topic)
    trace = getattr(service, "prompt_trace", lambda _key: {})("outline")
    revision = GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
        outline,
        legacy_path="text_generation/outline_selected.json",
        prompt_revision_id=trace.get("prompt_revision_id"),
        generation_run_id=trace.get("generation_run_id"),
        provider=trace.get("provider"),
        model=trace.get("model"),
        metadata={
            "render_id": trace.get("render_id"),
            "prompt_source": trace.get("prompt_source"),
            "configuration_sha256": trace.get("configuration_sha256"),
        },
    )
    outline_path = get_text_generation_dir(topic) / "outline_selected.json"
    log(f"[TEXT] Outline generated | Path={outline_path}")

    return {
        "outline_path": str(outline_path),
        "outline_revision_id": revision.revision_id,
    }


def _read_topic_context(topic: str) -> str:
    context_path = DATA_DIR / topic / "context.txt"
    if not context_path.exists():
        return ""
    if not context_path.is_file():
        raise ValidationError(f"context path is not a file: {context_path}")
    return context_path.read_text(encoding="utf-8").strip()


def _read_facts_text(facts_path_value: str | None) -> str:
    if not facts_path_value:
        return ""

    facts_path = Path(facts_path_value)
    if not facts_path.exists():
        raise ValidationError(f"facts file not found: {facts_path}")
    if not facts_path.is_file():
        raise ValidationError(f"facts path is not a file: {facts_path}")

    facts = yaml.safe_load(facts_path.read_text(encoding="utf-8"))
    return _format_facts(facts)


def _format_facts(facts: Any) -> str:
    if not isinstance(facts, list):
        raise ValidationError("facts.yaml must contain a list")

    lines = []
    for index, fact in enumerate(facts, start=1):
        if isinstance(fact, dict):
            if fact.get("verified") is False:
                continue
            text = str(fact.get("text") or "").strip()
            fact_id = str(fact.get("id") or f"fact_{index:03d}").strip()
            scope = str(fact.get("verification_scope") or "").strip()
        else:
            text = str(fact or "").strip()
            fact_id = f"fact_{index:03d}"
            scope = ""

        if text:
            scope_note = f" [{scope}; not internet-verified]" if scope else ""
            lines.append(f"- {fact_id}:{scope_note} {text}")

    return "\n".join(lines)


def _context_config(context: dict) -> object | None:
    if not isinstance(context, dict):
        return None
    return context.get("config")


def _validate_topic(topic: str) -> None:
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")
