from datetime import datetime
import sys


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


def normalize_console_markers(message: str) -> str:
    normalized = str(message)
    for marker, replacement in _CONSOLE_MARKER_REPLACEMENTS:
        normalized = normalized.replace(marker, replacement)
    return normalized


def log(message: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {normalize_console_markers(message)}"
    try:
        print(line)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or "utf-8"
        safe_line = line.encode(encoding, errors="replace").decode(
            encoding,
            errors="replace",
        )
        print(safe_line)
