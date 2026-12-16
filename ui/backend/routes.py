"""Match API paths and HTTP methods to their request handlers."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

from ui.backend.command_builder import (
    build_delete_command,
    build_run_command,
    build_topic_command,
)
from ui.backend.contract import build_ui_contract
from ui.backend.command_runner import run_command
from ui.backend.response import (
    error_response,
    json_response,
    structured_error_response,
    text_response,
    write_response,
)
from ui.backend.topics_reader import load_topics
from ui.backend.validation import ValidationError
from ui.backend.workspace_api import (
    ApiError,
    WorkspaceApi,
    handle_workspace_request,
    read_json_body,
)


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/frontend/index.html": ("index.html", "text/html; charset=utf-8"),
    "/frontend/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/frontend/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/frontend/api.js": ("api.js", "application/javascript; charset=utf-8"),
    "/frontend/state.js": ("state.js", "application/javascript; charset=utf-8"),
    "/frontend/views.js": ("views.js", "application/javascript; charset=utf-8"),
    "/frontend/i18n.js": ("i18n.js", "application/javascript; charset=utf-8"),
    "/frontend/help-content.js": ("help-content.js", "application/javascript; charset=utf-8"),
    "/frontend/tutorial.js": ("tutorial.js", "application/javascript; charset=utf-8"),
    "/frontend/repurpose.js": ("repurpose.js", "application/javascript; charset=utf-8"),
    "/frontend/field-help.js": ("field-help.js", "application/javascript; charset=utf-8"),
    "/frontend/i18n/en.json": ("i18n/en.json", "application/json; charset=utf-8"),
    "/frontend/i18n/ru.json": ("i18n/ru.json", "application/json; charset=utf-8"),
    "/frontend/text-factory-mark.png": ("text-factory-mark.png", "image/png"),
}
_WORKSPACE_API: WorkspaceApi | None = None
_WORKSPACE_API_LOCK = threading.Lock()


def get_default_workspace_api() -> WorkspaceApi:
    global _WORKSPACE_API
    with _WORKSPACE_API_LOCK:
        if _WORKSPACE_API is None:
            _WORKSPACE_API = WorkspaceApi()
        return _WORKSPACE_API


class UIHandler(BaseHTTPRequestHandler):
    workspace_api_factory = staticmethod(get_default_workspace_api)

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def __getattr__(self, name: str):
        if name.startswith("do_"):
            method = name.removeprefix("do_")
            return lambda: self.handle_unsupported_method(method)
        raise AttributeError(name)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if not self.authorize_api_request("GET", path):
            return

        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            self.serve_frontend_file(filename, content_type)
            return

        if path == "/api/topics":
            json_response(self, {"topics": load_topics()})
            return

        if path == "/api/contract":
            json_response(self, build_ui_contract())
            return

        if self.handle_workspace_api("GET"):
            return

        self.write_not_found(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if not self.authorize_api_request("POST", path):
            return

        if path not in {"/api/command", "/api/run"}:
            if self.handle_workspace_api("POST"):
                return
            self.write_not_found(path)
            return

        try:
            payload = self.read_json()
        except ApiError as exc:
            self.write_api_error(exc)
            return
        action = str(payload.get("action", "run")).strip()

        try:
            args = build_command(action, payload)
        except ValidationError as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, run_command(args).to_dict())

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if not self.authorize_api_request("PUT", path):
            return
        if self.handle_workspace_api("PUT"):
            return
        self.write_not_found(path)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if not self.authorize_api_request("DELETE", path):
            return
        if self.handle_workspace_api("DELETE"):
            return
        self.write_not_found(path)

    def handle_unsupported_method(self, method: str) -> None:
        path = urlparse(self.path).path
        if not self.authorize_api_request(method, path):
            return
        if path.startswith("/api/"):
            if self.handle_workspace_api(method):
                return
            self.write_not_found(path)
            return
        error_response(self, "Method not allowed", status=405)

    def write_not_found(self, path: str) -> None:
        if path.startswith("/api/"):
            structured_error_response(
                self,
                code="NOT_FOUND",
                message="Requested API endpoint was not found",
                status=404,
            )
            return
        error_response(self, "Not found", status=404)

    def handle_workspace_api(self, method: str) -> bool:
        return handle_workspace_request(
            self,
            method,
            self.workspace_api_factory(),
        )

    def serve_frontend_file(self, filename: str, content_type: str) -> None:
        path = FRONTEND_DIR / filename
        if not path.exists():
            error_response(self, "Frontend asset not found.", status=500)
            return

        if content_type.startswith("image/"):
            write_response(self, path.read_bytes(), content_type, 200)
            return
        text_response(
            self,
            path.read_text(encoding="utf-8"),
            content_type=content_type,
        )

    def read_json(self) -> dict:
        return read_json_body(self)

    def authorize_api_request(self, method: str, path: str) -> bool:
        if not path.startswith("/api/"):
            return True
        try:
            _validate_api_request(self, method)
        except ApiError as exc:
            self.write_api_error(exc)
            return False
        return True

    def write_api_error(self, error: ApiError) -> None:
        structured_error_response(
            self,
            code=error.code,
            message=error.message,
            status=error.status,
            details=error.details,
        )

    def log_message(self, format: str, *args: object) -> None:
        print(f"[ui] {self.address_string()} - {format % args}")


def optional_str(value: object) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def optional_bool(value: object) -> bool:
    return value is True


def build_command(action: str, payload: dict) -> list[str]:
    if action == "run":
        return build_run_command(
            topic=str(payload.get("topic", "")),
            mode=str(payload.get("mode", "")),
            product=optional_str(payload.get("product")),
        )

    if action == "delete_explicit":
        return build_delete_command(
            target=str(payload.get("target", "")),
            topic=str(payload.get("topic", "")),
            artifact_path=optional_str(payload.get("path")),
            step=optional_str(payload.get("step")),
            yes=optional_bool(payload.get("yes")),
            force=optional_bool(payload.get("force")),
            dry_run=optional_bool(payload.get("dryRun")),
        )

    return build_topic_command(
        action,
        optional_str(payload.get("topic")),
        overwrite=optional_bool(payload.get("overwrite")),
    )


def _validate_api_request(
    handler: BaseHTTPRequestHandler,
    method: str,
) -> None:
    host = handler.headers.get("Host", "").strip()
    try:
        parsed_host = urlparse(f"http://{host}")
        host_port = parsed_host.port
    except ValueError as exc:
        raise ApiError("INVALID_HOST", "API Host header is invalid", 400) from exc
    if (
        not host
        or parsed_host.username is not None
        or parsed_host.password is not None
        or parsed_host.path not in {"", "/"}
        or parsed_host.hostname not in {"127.0.0.1", "localhost", "::1"}
        or host_port is not None and not 1 <= host_port <= 65535
    ):
        raise ApiError(
            "INVALID_HOST",
            "The local API accepts loopback Host headers only",
            400,
        )
    if method.upper() in {"GET", "HEAD"}:
        return
    fetch_site = handler.headers.get("Sec-Fetch-Site", "").strip().casefold()
    origin = handler.headers.get("Origin")
    if fetch_site == "cross-site":
        raise ApiError(
            "FORBIDDEN_ORIGIN",
            "Cross-origin API requests are not allowed",
            403,
        )
    if origin is None:
        return
    parsed_origin = urlparse(origin)
    if (
        parsed_origin.scheme != "http"
        or parsed_origin.netloc.casefold() != host.casefold()
        or parsed_origin.path not in {"", "/"}
        or parsed_origin.params
        or parsed_origin.query
        or parsed_origin.fragment
    ):
        raise ApiError(
            "FORBIDDEN_ORIGIN",
            "Cross-origin API requests are not allowed",
            403,
        )
