from __future__ import annotations

from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.provider_diagnostics import normalize_provider_diagnostic
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.artifact_store import (
    PROVIDER_DIAGNOSTICS_DIR_NAME,
    TEXT_GENERATION_DIR_NAME,
)
from core.production.content.text_generation.io import read_json


class ProviderDiagnosticsService:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def list_diagnostics(self, topic: str, *, limit: int = 20) -> dict[str, Any]:
        topic_id = validate_topic_id(topic)
        root = ensure_within_root(
            self.output_dir
            / topic_id
            / TEXT_GENERATION_DIR_NAME
            / PROVIDER_DIAGNOSTICS_DIR_NAME,
            self.output_dir / topic_id,
        )
        diagnostics = []
        if root.exists() and root.is_dir():
            for path in sorted(root.glob("*/*.json"), key=_mtime, reverse=True):
                diagnostics.append(
                    {
                        "path": str(path),
                        "metadata": normalize_provider_diagnostic(read_json(path)),
                    }
                )
                if len(diagnostics) >= limit:
                    break
        return {
            "topic": topic_id,
            "diagnostics": diagnostics,
        }


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0
