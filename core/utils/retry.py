import time
from core.utils.logger import log


def retry_call(fn,*,retries: int = 3,base_delay: float = 1.5,step_name: str = "unknown",):
    """
    Execute a function with retry + exponential backoff.
    """

    last_error = None

    for attempt in range(1, retries + 1):

        try:
            return fn()

        except Exception as e:

            last_error = e

            if attempt >= retries:
                break

            delay = base_delay ** attempt

            log(
                f"⚠ RETRY {attempt}/{retries} | "
                f"{step_name} | waiting {delay:.2f}s | {e}")

            time.sleep(delay)

    raise last_error