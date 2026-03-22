import threading


class StepTimeout(Exception):
    pass


def run_with_timeout(fn, timeout_sec: int):
    result = {}
    error = {}

    def target():
        try:
            result["value"] = fn()
        except Exception as e:
            error["value"] = e

    thread = threading.Thread(target=target)
    thread.start()
    thread.join(timeout_sec)

    if thread.is_alive():
        raise StepTimeout(f"Step exceeded timeout ({timeout_sec}s)")

    if "value" in error:
        raise error["value"]

    return result.get("value")