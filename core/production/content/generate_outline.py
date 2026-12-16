"""Generate an outline from the validated topic and its source statements."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.artifacts.generated_revision_service import (
    GeneratedArtifactRecorder,
)
from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.production.content.text_generation import (
    StructuredTextGenerationService,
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

    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
        data_dir=DATA_DIR,
        output_dir=OUTPUT_DIR,
        generation_run_id=_context_text(
            context,
            "generation_run_id",
            "run_id",
        ),
    )
    service.generate_outline(
        topic=topic,
        context_text=_read_topic_context(topic),
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    outline = load_selected_outline(topic)
    revision = GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
        outline,
        legacy_path="text_generation/outline_selected.json",
        **_generation_revision_context(context, service, mock),
    )
    outline_path = ArtifactCompatibilityService(OUTPUT_DIR).materialize_active(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
    )
    if outline_path is None:
        raise ValidationError("outline compatibility mirror was not materialized")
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


def _generation_revision_context(
    context: dict,
    service: StructuredTextGenerationService,
    mock: bool,
) -> dict[str, str | None]:
    config = _context_config(context)
    provider_instance = getattr(service, "provider", None)
    provider_name = getattr(service, "provider_name", None)
    if not isinstance(provider_name, str) or not provider_name:
        provider_name = getattr(provider_instance, "name", None)
    if not isinstance(provider_name, str) or not provider_name:
        provider_name = (
            provider_instance.__class__.__name__
            if provider_instance is not None
            else None
        )
    provider = "mock" if mock else _config_value(
        config,
        "script",
        "generation",
        "provider",
    )
    model = _config_value(config, "script", "generation", "model")
    get_prompt_revision_id = getattr(
        service,
        "get_prompt_revision_id",
        None,
    )
    prompt_revision_id = (
        get_prompt_revision_id()
        if callable(get_prompt_revision_id)
        else None
    )
    return {
        "generation_run_id": (
            getattr(service, "generation_run_id", None)
            or _context_text(context, "generation_run_id", "run_id")
        ),
        "prompt_revision_id": (
            prompt_revision_id
            or _context_text(context, "prompt_revision_id")
        ),
        "provider": provider or provider_name,
        "model": (
            getattr(service, "model", None)
            or model
            or getattr(provider_instance, "model", None)
        ),
    }


def _context_text(context: dict, *keys: str) -> str | None:
    for key in keys:
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _config_value(config: object | None, *path: str) -> str | None:
    value: Any = config
    for key in path:
        if isinstance(value, dict):
            value = value.get(key)
        else:
            value = getattr(value, key, None)
        if value is None:
            return None
    return str(value) if value is not None else None


def _validate_topic(topic: str) -> None:
    validate_topic_id(topic)
