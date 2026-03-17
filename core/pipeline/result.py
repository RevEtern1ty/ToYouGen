from dataclasses import dataclass,field
from typing import Optional
from typing import List
from typing import Dict
from time import time
from pathlib import Path
from typing import Any
import json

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
    steps: List[StepResult] = field(default_factory=list)

    artifacts: Dict[str, str] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)

    started_at: float = field(default_factory=time)
    finished_at: float = 0.0

    def add(self, step: StepResult) -> None:
        self.steps.append(step)

    def is_success(self) -> bool:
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

        path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",)
        return path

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