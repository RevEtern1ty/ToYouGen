from pathlib import Path

import yaml

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.production.content.providers.mock_text_provider import MockTextProvider
from core.production.content.providers.provider_factory import create_text_provider
from core.production.content.script_prompt_builder import build_script_prompt
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError

_MISSING = object()


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    """
    Main entry point for script generation logic.
    Generates a script using validated facts from facts.yaml
    and saves the output to output/{topic}/script.txt
    """
    log(f"[TEXT] Generating script | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}
    context = context or {}

    # Resolve input artifact
    facts_path = artifacts.get("facts_path")

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"

    # Ensure output directory exists
    topic_dir.mkdir(parents=True, exist_ok=True)

    # Validate artifact input
    if not facts_path:
        raise ValidationError("facts_path artifact missing")

    facts_path = Path(facts_path)

    # Validate topic input
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Validate facts existence
    if not facts_path.exists():
        raise ValidationError(f"facts file not found: {facts_path}")

    # Loading & Validation facts
    facts = yaml.safe_load(facts_path.read_text(encoding="utf-8"))
    if not isinstance(facts, list):
        raise ValidationError("facts.yaml must contain a list")

    # Extract verified fact texts
    verified_facts = [
        fact["text"]
        for fact in facts
        if isinstance(fact, dict)
        and fact.get("verified") is True
        and fact.get("text")
    ]

    if not verified_facts:
        raise ValidationError("No verified facts found")

    config = _context_config(context)
    prompt = build_script_prompt(
        topic=topic,
        context_text=_read_topic_context(topic),
        facts_text=_format_facts(verified_facts),
        config=config,
    )

    provider = _create_provider(config=config, mock=mock)

    try:
        script = provider.generate(prompt)
    except GenerationError:
        raise
    except Exception as exc:
        raise GenerationError(f"Text provider failed: {exc}") from exc

    if not script or not script.strip():
        raise GenerationError("Generated script is empty")

    # Save result
    script_path.write_text(script, encoding="utf-8")

    log(f"[TEXT] Script generated | Path={script_path} | Lines={len(script.splitlines())}")

    return {
        "facts_path": str(facts_path),
        "script_path": str(script_path),
        "script_lines": len(script.splitlines()),
        "facts_used": len(verified_facts),
        "mock": mock,
    }


def _read_topic_context(topic: str) -> str:
    context_path = DATA_DIR / topic / "context.txt"
    if not context_path.exists():
        return ""
    if not context_path.is_file():
        raise ValidationError(f"context path is not a file: {context_path}")
    return context_path.read_text(encoding="utf-8").strip()


def _format_facts(facts: list[str]) -> str:
    return "\n".join(f"- {fact}" for fact in facts)


def _context_config(context: dict) -> object | None:
    if not isinstance(context, dict):
        return None
    return context.get("config")


def _create_provider(config: object | None, mock: bool):
    if mock:
        return MockTextProvider()

    if not _has_configured_text_provider(config):
        return MockTextProvider()

    try:
        return create_text_provider(config, mock=False)
    except NotImplementedError as exc:
        raise GenerationError(str(exc)) from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _has_configured_text_provider(config: object | None) -> bool:
    if config is None:
        return False

    text_config = _config_value(config, "text")
    if text_config is _MISSING:
        text_config = config

    provider = _config_value(text_config, "provider")
    return isinstance(provider, str) and bool(provider.strip())


def _config_value(config: object, name: str) -> object:
    if isinstance(config, dict) and name in config:
        return config[name]
    if hasattr(config, name):
        return getattr(config, name)
    return _MISSING
