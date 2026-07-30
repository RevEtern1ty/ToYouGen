from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler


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
    handler.end_headers()
    handler.wfile.write(body)
