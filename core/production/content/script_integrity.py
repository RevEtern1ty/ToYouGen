"""Compute content digests used to detect stale script derivatives."""

import hashlib
import re
from pathlib import Path


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def calculate_file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def calculate_script_sha256(path: str | Path) -> str:
    return calculate_file_sha256(path)


def is_sha256(value: object) -> bool:
    return isinstance(value, str) and SHA256_RE.fullmatch(value) is not None
