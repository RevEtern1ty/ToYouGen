import time


class ProgressTracker:

    def __init__(self, step: str, total: int):

        self.step = step
        self.total = total
        self.done = 0
        self.start_time = time.time()

    def update(self):

        self.done += 1

        percent = int((self.done / self.total) * 100)

        elapsed = time.time() - self.start_time

        eta = 0
        if self.done > 0:
            eta = elapsed / self.done * (self.total - self.done)

        print(
            f"[{self.step}] "
            f"{self.done}/{self.total} "
            f"({percent}%) "
            f"ETA {int(eta)}s")