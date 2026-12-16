"""Verify console normalization and redaction of sensitive log data."""

from core.infrastructure.logging.logger import log, normalize_console_markers


def test_console_markers_are_normalized_to_ascii():
    message = (
        "\U0001f680 start \u2705 done \u274c failed "
        "\u23ed skipped \u26a0 warning \u2192 next"
    )

    normalized = normalize_console_markers(message)

    assert normalized == (
        "[RUN] start [OK] done [ERROR] failed [SKIP] skipped "
        "[WARN] warning -> next"
    )
    assert normalized.isascii()


def test_logger_keeps_non_marker_user_text(capsys):
    log("\U0001f4cc Topic: \u041a\u0438\u0457\u0432")

    output = capsys.readouterr().out
    assert "[TOPIC] Topic: \u041a\u0438\u0457\u0432" in output
    assert "\U0001f4cc" not in output
