import time

from core.infrastructure.logging.logger import log


class ProgressTracker:

    def __init__(self, step: str, total: int)-> None:

        self.step = step
        self.total = max(total,0)
        self.done = 0
        self.start_time = time.time()

    def update(self,increment: int=1)-> None:

        self.done += increment

        if self.total <= 0:
            percent = 100 if self.done > 0 else 0
            eta = 0
        else:
            safe_done = min(self.done, self.total)
            percent = int((safe_done / self.total) * 100)

        elapsed = time.time() - self.start_time

        eta = 0
        if self.done > 0:
            eta = elapsed / self.done * (self.total - self.done)

        log(
            f"[{self.step}] "
            f"{self.done}/{self.total} "
            f"({percent}%) "
            f"ETA {int(eta)}s")