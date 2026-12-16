"""Limit how long the caller waits for a step running in a worker thread."""

import threading
from collections.abc import Callable
from typing import TypeVar

from exceptions.base import ToYouGenError

T = TypeVar("T")

class StepTimeout(ToYouGenError):
    """Raised when a step execution exceeds the configured timeout."""

    exit_code = 3


def run_with_timeout(fn: Callable[[], T], timeout_sec: int | float)-> T:
    """
     Run a function with a soft timeout.

    Important:
    This implementation does NOT forcibly stop the underlying function.
    If the timeout is exceeded, the caller stops waiting and raises StepTimeout,
    but the worker thread may still continue running in the background.

     """

    if timeout_sec <= 0:
        raise ValueError("timeout_sec must be > 0")

    result: dict[str, T] = {}
    error: dict[str, Exception] = {}

    def target()-> None:
        try:
            result["value"] = fn()
        except Exception as e:
            error["value"] = e

    thread = threading.Thread(target=target,daemon=True)
    thread.start()
    thread.join(timeout_sec)

    if thread.is_alive():
        raise StepTimeout(f"Step exceeded timeout ({timeout_sec}s)")

    if "value" in error:
        raise error["value"]

    if "value" not in result:
        raise RuntimeError("Timeout wrapper finished without result or exception")

    return result["value"]
