"""Extract statements from the local context file for later comparison."""

import re

import yaml

from core.infrastructure.logging.logger import log
from core.infrastructure.storage import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.atomic import atomic_write_text
from exceptions.validation import ValidationError

SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+")


def run(topic: str, artifacts: dict | None = None, mock: bool = False) -> dict:
    """
    Extract local source statements from context.txt for downstream generation.
    This step does not perform internet or independent source verification.
    """
    log(f"[FACTS] Extracting local statements | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}

    topic_input_dir = DATA_DIR / topic
    context_path = topic_input_dir / "context.txt"

    if not context_path.exists():
        raise ValidationError(f"Missing context file: {context_path}")

    context = context_path.read_text(encoding="utf-8").strip()
    if not context:
        raise ValidationError("Context file is empty")

    topic_dir = OUTPUT_DIR / topic
    facts_path = topic_dir / "facts.yaml"
    topic_dir.mkdir(parents=True, exist_ok=True)

    sentences = [
        sentence.strip()
        for sentence in SENTENCE_BOUNDARY_RE.split(context)
        if sentence.strip()
    ]
    if not sentences:
        raise ValidationError("No factual statements found in context")

    facts = [
        {
            "id": f"fact_{index:03d}",
            "text": sentence,
            "verified": True,
            "verification_scope": "local_context_only",
            "source_type": "context",
            "source_path": str(context_path),
            "internet_verified": False,
        }
        for index, sentence in enumerate(sentences, start=1)
    ]

    atomic_write_text(facts_path, yaml.safe_dump(facts, allow_unicode=True))

    log(
        f"[OK] Local statement extraction completed | "
        f"Facts={len(facts)} | Path={facts_path}"
    )

    return {
        "facts_path": str(facts_path),
        "facts_count": len(facts),
        "verification_scope": "local_context_only",
        "internet_verification_performed": False,
    }
