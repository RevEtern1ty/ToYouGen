"""Build HTTP responses for JSON, downloads and ranged media playback."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path


def json_response(handler: BaseHTTPRequestHandler, data: dict, status: int = 200) -> None:
    body = json.dumps(data, indent=2).encode("utf-8")
    write_response(handler, body, "application/json; charset=utf-8", status)


def text_response(
    handler: BaseHTTPRequestHandler,
    text: str,
    *,
    content_type: str,
    status: int = 200,
) -> None:
    write_response(handler, text.encode("utf-8"), content_type, status)


def error_response(handler: BaseHTTPRequestHandler, message: str, status: int = 400) -> None:
    json_response(
        handler,
        {
            "success": False,
            "error": message,
            "output": message,
            "command": "",
        },
        status=status,
    )


def structured_error_response(
    handler: BaseHTTPRequestHandler,
    *,
    code: str,
    message: str,
    status: int,
    details: dict | None = None,
) -> None:
    json_response(
        handler,
        {
            "error": {
                "code": code,
                "message": message,
                "details": dict(details or {}),
            }
        },
        status=status,
    )


def write_response(
    handler: BaseHTTPRequestHandler,
    body: bytes,
    content_type: str,
    status: int,
) -> None:
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    _write_security_headers(handler)
    handler.end_headers()
    handler.wfile.write(body)


def write_file_response(
    handler: BaseHTTPRequestHandler,
    path: Path,
    content_type: str,
    *,
    download_name: str | None = None,
) -> None:
    """Stream one local file with single-range support for HTML media controls."""
    selected = Path(path)
    if download_name is not None and (
        not download_name
        or Path(download_name).name != download_name
        or any(character in download_name for character in ('"', "\r", "\n"))
    ):
        raise ValueError("download_name must be a safe filename")
    size = selected.stat().st_size
    range_header = handler.headers.get("Range")
    try:
        selected_range = parse_byte_range(range_header, size)
    except ValueError:
        handler.send_response(416)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", "0")
        handler.send_header("Content-Range", f"bytes */{size}")
        handler.send_header("Accept-Ranges", "bytes")
        _write_security_headers(handler)
        handler.end_headers()
        return

    if selected_range is None:
        start, end, status = 0, max(size - 1, 0), 200
    else:
        start, end = selected_range
        status = 206
    length = 0 if size == 0 else end - start + 1
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(length))
    handler.send_header("Accept-Ranges", "bytes")
    if download_name is not None:
        handler.send_header(
            "Content-Disposition",
            f'attachment; filename="{download_name}"',
        )
    if status == 206:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    _write_security_headers(handler)
    handler.end_headers()
    if not length:
        return
    with selected.open("rb") as stream:
        stream.seek(start)
        remaining = length
        while remaining:
            chunk = stream.read(min(64 * 1024, remaining))
            if not chunk:
                break
            handler.wfile.write(chunk)
            remaining -= len(chunk)


def parse_byte_range(value: str | None, size: int) -> tuple[int, int] | None:
    """Parse a single RFC 7233 byte range, returning inclusive offsets."""
    if value is None:
        return None
    if size <= 0 or not value.startswith("bytes="):
        raise ValueError("unsatisfiable byte range")
    raw = value[6:].strip()
    if not raw or "," in raw or "-" not in raw:
        raise ValueError("only one byte range is supported")
    start_text, end_text = raw.split("-", 1)
    if not start_text:
        if not end_text.isdigit() or int(end_text) <= 0:
            raise ValueError("invalid suffix byte range")
        length = min(int(end_text), size)
        return size - length, size - 1
    if not start_text.isdigit() or (end_text and not end_text.isdigit()):
        raise ValueError("invalid byte range")
    start = int(start_text)
    if start >= size:
        raise ValueError("unsatisfiable byte range")
    end = size - 1 if not end_text else min(int(end_text), size - 1)
    if end < start:
        raise ValueError("invalid byte range")
    return start, end


def _write_security_headers(handler: BaseHTTPRequestHandler) -> None:
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Cross-Origin-Resource-Policy", "same-origin")
    handler.send_header(
        "Content-Security-Policy",
        "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
        "form-action 'self'; img-src 'self' data:; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; connect-src 'self'; media-src 'self'",
    )
    if str(getattr(handler, "path", "")).split("?", 1)[0].startswith("/api/"):
        handler.send_header("Cache-Control", "no-store")
