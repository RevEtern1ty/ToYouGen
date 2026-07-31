from __future__ import annotations

import json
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
    WorkspaceApi,
    handle_workspace_request,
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

    def __getattr__(self, name: str):
        if name.startswith("do_"):
            method = name.removeprefix("do_")
            return lambda: self.handle_unsupported_method(method)
        raise AttributeError(name)

    def do_GET(self) -> None:
        path = urlparse(self.path).path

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

        if path not in {"/api/command", "/api/run"}:
            if self.handle_workspace_api("POST"):
                return
            self.write_not_found(path)
            return

        payload = self.read_json()
        action = str(payload.get("action", "run")).strip()

        try:
            args = build_command(action, payload)
        except ValidationError as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, run_command(args).to_dict())

    def do_PUT(self) -> None:
        if self.handle_workspace_api("PUT"):
            return
        self.write_not_found(urlparse(self.path).path)

    def do_DELETE(self) -> None:
        if self.handle_workspace_api("DELETE"):
            return
        self.write_not_found(urlparse(self.path).path)

    def handle_unsupported_method(self, method: str) -> None:
        path = urlparse(self.path).path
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
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}

        return data if isinstance(data, dict) else {}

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
