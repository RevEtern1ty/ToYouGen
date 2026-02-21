from dataclasses import dataclass,field
from typing import Optional
from typing import List
from typing import Dict
from time import time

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