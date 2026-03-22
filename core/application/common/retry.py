import time
from core.infrastructure.logging.logger import log


def retry_call(fn,*,retries: int = 3,step_name: str = "unknown",):
    """
    Execute a function with retry + exponential backoff.
    """

    last_error = None

    for attempt in range(1, retries + 1):

        try:
            return fn()

        except Exception as e:

            last_error = e

            if attempt < retries:
                wait = round(1.5 * attempt, 2)
                log(f"⚠ Retry {attempt}/{retries} | {step_name} | waiting {wait}s | {e}")
                time.sleep(wait)
            else:
               log(f"⚠ Retry {attempt}/{retries} | {step_name} | final attempt failed | {e}")

    raise last_error