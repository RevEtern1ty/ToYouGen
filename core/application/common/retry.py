"""Retry transient operations according to the configured attempt policy."""

import time

from collections.abc import Callable
from typing import TypeVar
from core.infrastructure.logging.logger import log

T = TypeVar("T")


def retry_call(fn: Callable[[], T],*,retries: int = 3,step_name: str = "unknown",
               base_delay: float = 1.5,backoff_mode: str = "linear",
               retry_exceptions: tuple[type[Exception], ...] = (Exception,),
               should_retry: Callable[[Exception], bool] | None = None,) -> T:
    """
     Execute a function with retry and configurable backoff.
    """

    if retries < 1:
        raise ValueError("retries must be >= 1")

    if base_delay < 0:
        raise ValueError("base_delay must be >= 0")

    if backoff_mode not in {"linear", "exponential"}:
        raise ValueError("backoff_mode must be 'linear' or 'exponential'")

    last_error: Exception | None = None

    for attempt in range(1, retries + 1):

        try:
            return fn()

        except retry_exceptions as e:

            last_error = e

            if should_retry is not None and not should_retry(e):
                log(
                    f"Non-retryable failure | {step_name} | "
                    f"{type(e).__name__}: {e}"
                )
                raise

            if attempt >= retries:
                log(
                    f"[ERROR] Retry {attempt}/{retries} | "
                    f"{step_name} | final attempt failed | {e}")
                raise

            if backoff_mode == "linear":
                wait = round(base_delay * attempt, 2)
            else:
                wait = round(base_delay * (2 ** (attempt - 1)), 2)

            log(
                f"[WARN] Retry {attempt}/{retries} | "
                f"{step_name} | waiting {wait}s | {type(e).__name__}: {e}")
            time.sleep(wait)

    if last_error is None:
        raise RuntimeError("retry_call failed without capturing an exception")

    raise last_error
