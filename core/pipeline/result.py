"""Collect per-step outcomes and summarize the completed pipeline run."""

from dataclasses import dataclass,field
from typing import Optional
from typing import List
from typing import Dict
from time import time
from pathlib import Path
from typing import Any
import json

from core.infrastructure.storage.atomic import atomic_write_json
from core.pipeline.registry.products import DEFAULT_PRODUCT, SUPPORTED_PRODUCTS

@dataclass
class StepResult:
    # Step identity
    name: str

    # Outcome
    success: bool

    # Timing
    duration_sec: float = 0.0

    # Optional details
    message: Optional[str] = None
    error: Optional[str] = None
    artifacts: Dict[str, str] = field(default_factory=dict)

@dataclass
class PipelineResult:
    topic: str
    mode: str  # "MOCK" | "REAL"
    product: str = DEFAULT_PRODUCT
    text_provider: str | None = None
    topic_status_at_start: str | None = None
    fail_fast: bool | None = None
    provenance: Dict[str, Any] = field(default_factory=dict)
    outcome: str = "pending"
    steps: List[StepResult] = field(default_factory=list)

    artifacts: Dict[str, str] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)

    started_at: float = field(default_factory=time)
    finished_at: float = 0.0

    def add(self, step: StepResult) -> None:
        self.steps.append(step)

    def is_success(self) -> bool:
        if self.outcome in {"failed", "topic_locked"}:
            return False
        if self.outcome in {"succeeded", "dry_run", "nothing_to_resume"}:
            return True
        return all(s.success for s in self.steps)

    def total_duration_sec(self) -> float:
        if self.finished_at <= 0:
            return 0.0
        return max(0.0, self.finished_at - self.started_at)

    def summary_lines(self) -> List[str]:
        lines = []
        for s in self.steps:
            status = "OK" if s.success else "FAIL"
            lines.append(f"{status:4} | {s.name:18} | {s.duration_sec:.2f}s | {s.message or ''}".rstrip())
        return lines

    def to_dict(self) -> dict:
        return {
            "topic": self.topic,
            "mode": self.mode,
            "product": self.product,
            "text_provider": self.text_provider,
            "topic_status_at_start": self.topic_status_at_start,
            "fail_fast": self.fail_fast,
            "provenance": self.provenance,
            "outcome": self.outcome,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total_duration_sec": self.total_duration_sec(),
            "success": self.is_success(),
            "artifacts": self.artifacts,
            "context": {
                k: str(v) for k, v in self.context.items()
            },
            "steps": [
                {
                    "name": s.name,
                    "success": s.success,
                    "duration_sec": s.duration_sec,
                    "message": s.message,
                    "error": s.error,
                    "artifacts": s.artifacts,
                }
                for s in self.steps
            ],
        }

    def save(self, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "pipeline_result.json"
        return atomic_write_json(path, self.to_dict())

    def merge_artifacts(self, new_artifacts: Dict[str, str]) -> None:
        """
        Merge artifacts produced by a pipeline step into global artifact registry.
        Later steps can access these artifacts.
        """
        if not new_artifacts:
            return

        self.artifacts.update(new_artifacts)

    def set_context(self, key: str, value: Any) -> None:
        self.context[key] = value

    def get_context(self, key: str) -> Any:
        return self.context.get(key)


def read_pipeline_product(output_dir: Path) -> str:
    path = output_dir / "pipeline_result.json"
    if not path.exists() or not path.is_file():
        return DEFAULT_PRODUCT

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_PRODUCT

    product = data.get("product") if isinstance(data, dict) else None
    if product in SUPPORTED_PRODUCTS:
        return product
    return DEFAULT_PRODUCT
