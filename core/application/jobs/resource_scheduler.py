"""Schedule work against the available execution resources."""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Any, Callable

from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ResourceBudget:
    max_running: int = 4
    max_queue: int = 32
    provider_workers: int = 2
    io_workers: int = 2
    cpu_workers: int = 2
    render_workers: int = 1

    def __post_init__(self) -> None:
        for field, value in asdict(self).items():
            minimum = 0 if field == "max_queue" else 1
            if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                raise ValidationError(f"scheduler {field} must be >= {minimum}")

    def resource_limit(self, resource_class: str) -> int:
        return {
            "provider": self.provider_workers,
            "io": self.io_workers,
            "cpu": self.cpu_workers,
            "render": self.render_workers,
        }.get(resource_class, self.cpu_workers)


class ResourceScheduler:
    """Bounded in-process executor for persisted application jobs."""

    def __init__(self, budget: ResourceBudget | None = None) -> None:
        self.budget = budget or ResourceBudget()
        self._capacity = threading.BoundedSemaphore(
            self.budget.max_running + self.budget.max_queue
        )
        self._running = threading.BoundedSemaphore(self.budget.max_running)
        self._executors = {
            resource: ThreadPoolExecutor(
                max_workers=self.budget.resource_limit(resource),
                thread_name_prefix=f"toyougen-{resource}",
            )
            for resource in ("provider", "io", "cpu", "render")
        }
        self._futures: dict[str, Future[Any]] = {}
        self._resources: dict[str, str] = {}
        self._states: dict[str, str] = {}
        self._lock = threading.RLock()

    def submit(
        self,
        task_id: str,
        resource_class: str,
        operation: Callable[[], Any],
    ) -> Future[Any]:
        if not isinstance(task_id, str) or not task_id:
            raise ValidationError("scheduler task_id must be non-empty")
        resource = self._resource(resource_class)
        with self._lock:
            if task_id in self._futures and not self._futures[task_id].done():
                raise ValidationError(f"scheduler task is already active: {task_id}")
            if not self._capacity.acquire(blocking=False):
                raise ValidationError(
                    f"job queue is full ({self.budget.max_queue} waiting); "
                    "wait for active work or cancel a queued job"
                )
            self._states[task_id] = "queued"
            self._resources[task_id] = resource
            try:
                future = self._executors[resource].submit(
                    self._run,
                    task_id,
                    operation,
                )
            except Exception:
                self._states.pop(task_id, None)
                self._resources.pop(task_id, None)
                self._capacity.release()
                raise
            self._futures[task_id] = future
            return future

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            future = self._futures.get(task_id)
            if future is None:
                return False
            cancelled = future.cancel()
            if cancelled:
                self._states[task_id] = "cancelled"
                self._capacity.release()
            return cancelled

    def future(self, task_id: str) -> Future[Any] | None:
        with self._lock:
            return self._futures.get(task_id)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            counts = {"queued": 0, "running": 0}
            resources: dict[str, dict[str, int]] = {}
            for task_id, state in self._states.items():
                if state in counts:
                    counts[state] += 1
                resource = self._resources.get(task_id, "cpu")
                bucket = resources.setdefault(
                    resource,
                    {"queued": 0, "running": 0, "limit": self.budget.resource_limit(resource)},
                )
                if state in {"queued", "running"}:
                    bucket[state] += 1
            return {
                "schema_version": 1,
                "max_running": self.budget.max_running,
                "max_queue": self.budget.max_queue,
                **counts,
                "resources": resources,
            }

    def shutdown(self, *, wait: bool = True) -> None:
        for executor in self._executors.values():
            executor.shutdown(wait=wait, cancel_futures=not wait)

    def _run(self, task_id: str, operation: Callable[[], Any]) -> Any:
        acquired = False
        try:
            self._running.acquire()
            acquired = True
            with self._lock:
                self._states[task_id] = "running"
            return operation()
        finally:
            with self._lock:
                if self._states.get(task_id) != "cancelled":
                    self._states[task_id] = "completed"
            if acquired:
                self._running.release()
            self._capacity.release()

    def _resource(self, value: str) -> str:
        if value not in self._executors:
            raise ValidationError(
                "resource_class must be provider, io, cpu, or render"
            )
        return value


def generation_resource_class(operation: str) -> str:
    if operation.startswith(("regenerate_", "generate_")):
        return "provider"
    if operation in {"validate_artifact", "fact_check_artifact", "analyze_content_quality"}:
        return "cpu"
    if operation == "assemble_final_script":
        return "io"
    return "cpu"
