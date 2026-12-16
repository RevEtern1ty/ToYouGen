"""Redact credentials, route console diagnostics and rotate application logs."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import re
import sys

from core.infrastructure.storage.paths import LOGS_DIR


_CONSOLE_MARKER_REPLACEMENTS = (
    ("\U0001f5bc\ufe0f", "[IMAGE]"),
    ("\u26a0\ufe0f", "[WARN]"),
    ("\U0001f680", "[RUN]"),
    ("\u25b6", "[RUN]"),
    ("\u2705", "[OK]"),
    ("\u2714", "[OK]"),
    ("\u274c", "[ERROR]"),
    ("\u2716", "[ERROR]"),
    ("\U0001f4a5", "[CRASH]"),
    ("\u23ed", "[SKIP]"),
    ("\U0001f512", "[LOCKED]"),
    ("\U0001f513", "[UNLOCKED]"),
    ("\U0001f510", "[LOCKS]"),
    ("\U0001f50d", "[CHECK]"),
    ("\U0001f4ca", "[PLAN]"),
    ("\u2699", "[CONFIG]"),
    ("\U0001f4e6", "[ARTIFACT]"),
    ("\U0001f4cc", "[TOPIC]"),
    ("\U0001f9ea", "[DRY-RUN]"),
    ("\U0001f916", "[AUTO]"),
    ("\U0001f501", "[RESUME]"),
    ("\U0001f9f9", "[CLEAN]"),
    ("\U0001f5d1", "[DELETE]"),
    ("\U0001f504", "[UPDATE]"),
    ("\u26a0", "[WARN]"),
    ("\u2192", "->"),
)

_FILE_LOGGER: logging.Logger | None = None
_SECRET_PATTERNS = (
    re.compile(
        r"(?i)\b(api[_-]?key|authorization|access[_-]?token|secret)"
        r"(\s*[:=]\s*)([^\s,;]+)"
    ),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+\-/]+=*"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
)


def normalize_console_markers(message: str) -> str:
    normalized = str(message)
    for marker, replacement in _CONSOLE_MARKER_REPLACEMENTS:
        normalized = normalized.replace(marker, replacement)
    return normalized


def redact_sensitive_text(message: str) -> str:
    redacted = str(message)
    redacted = _SECRET_PATTERNS[1].sub("Bearer [REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[0].sub(r"\1\2[REDACTED]", redacted)
    redacted = _SECRET_PATTERNS[2].sub("[REDACTED]", redacted)
    return redacted


def _file_logger() -> logging.Logger | None:
    global _FILE_LOGGER
    if _FILE_LOGGER is not None:
        return _FILE_LOGGER
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            LOGS_DIR / "app.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("toyougen.application")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    _FILE_LOGGER = logger
    return logger


_STDERR_LOGS = ContextVar("stderr_logs", default=False)


@contextmanager
def diagnostic_stream(use_stderr: bool):
    """Keep command output machine-readable without redirecting worker threads."""
    token = _STDERR_LOGS.set(use_stderr)
    try:
        yield
    finally:
        _STDERR_LOGS.reset(token)


def log(message: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    normalized = redact_sensitive_text(normalize_console_markers(message))
    line = f"[{ts}] {normalized}"
    stream = sys.stderr if _STDERR_LOGS.get() else sys.stdout
    try:
        print(line, file=stream)
    except UnicodeEncodeError:
        encoding = stream.encoding or "utf-8"
        safe_line = line.encode(encoding, errors="replace").decode(
            encoding,
            errors="replace",
        )
        print(safe_line, file=stream)
    file_logger = _file_logger()
    if file_logger is not None:
        file_logger.info(normalized)
