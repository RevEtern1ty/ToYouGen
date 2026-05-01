from __future__ import annotations

from typing import Any


def build_script_prompt(
    topic: str,
    context_text: str,
    facts_text: str,
    config: Any,
) -> str:
    topic_id = _clean_text(topic) or "unknown"
    context = _clean_text(context_text) or "No context provided."
    facts = _clean_text(facts_text) or "No facts provided."
    tone_style = _target_tone_style(config)

    sections = [
        "Write a clear script with a scene-like structure.",
        "",
        f"Topic ID: {topic_id}",
        "",
        "Context:",
        context,
        "",
        "Facts:",
        facts,
        "",
    ]

    if tone_style:
        sections.extend(
            [
                "Target tone/style:",
                tone_style,
                "",
            ]
        )

    sections.extend(
        [
            "Instructions:",
            "- Structure the script as scenes, using labels like 'Scene 1:'.",
            "- Keep the script clear, direct, and easy to narrate.",
            "- Use the context and facts as the factual source of truth.",
            "- Do not invent unsupported facts. If a detail is not supported, omit it.",
            "- Output a plain text script only. Do not use a markdown table.",
        ]
    )

    return "\n".join(sections)


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _target_tone_style(config: Any) -> str:
    values: list[str] = []

    for label, path in (
        ("tone", ("content", "tone")),
        ("style", ("content", "style")),
        ("tone", ("script", "tone")),
        ("style", ("script", "style")),
        ("tone", ("target_tone",)),
        ("style", ("target_style",)),
        ("tone", ("tone",)),
        ("style", ("style",)),
    ):
        value = _clean_text(_config_value(config, path))
        if value and f"{label}: {value}" not in values:
            values.append(f"{label}: {value}")

    return "; ".join(values)


def _config_value(config: Any, path: tuple[str, ...]) -> Any:
    value = config
    for key in path:
        if isinstance(value, dict):
            if key not in value:
                return None
            value = value[key]
            continue

        if not hasattr(value, key):
            return None
        value = getattr(value, key)

    return value
