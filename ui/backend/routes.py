from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

from ui.backend.command_builder import (
    build_clean_command,
    build_lock_command,
    build_run_command,
    build_topic_command,
    build_update_command,
)
from ui.backend.command_runner import run_command
from ui.backend.response import error_response, json_response, text_response
from ui.backend.topics_reader import load_topics
from ui.backend.validation import ValidationError


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/frontend/index.html": ("index.html", "text/html; charset=utf-8"),
    "/frontend/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/frontend/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


class UIHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            self.serve_frontend_file(filename, content_type)
            return

        if path == "/api/topics":
            json_response(self, {"topics": load_topics()})
            return

        error_response(self, "Not found", status=404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        if path not in {"/api/command", "/api/run"}:
            error_response(self, "Not found", status=404)
            return

        payload = self.read_json()
        action = str(payload.get("action", "run")).strip()

        try:
            args = build_command(action, payload)
        except ValidationError as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, run_command(args).to_dict())

    def serve_frontend_file(self, filename: str, content_type: str) -> None:
        path = FRONTEND_DIR / filename
        if not path.exists():
            error_response(self, "Frontend asset not found.", status=500)
            return

        text_response(self, path.read_text(encoding="utf-8"), content_type=content_type)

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


def build_command(action: str, payload: dict) -> list[str]:
    if action == "run":
        return build_run_command(
            topic=str(payload.get("topic", "")),
            mode=str(payload.get("mode", "")),
            product=optional_str(payload.get("product")),
        )

    if action in {"clean-step", "clean-all"}:
        return build_clean_command(
            action=action,
            topic=str(payload.get("topic", "")),
            step=optional_str(payload.get("step")),
        )

    if action in {"lock-step", "unlock-step", "lock-artifact", "unlock-artifact"}:
        return build_lock_command(
            action=action,
            topic=str(payload.get("topic", "")),
            step=optional_str(payload.get("step")),
            artifact=optional_str(payload.get("artifact")),
        )

    if action in {"update-step", "update-file"}:
        return build_update_command(
            action=action,
            topic=str(payload.get("topic", "")),
            step=optional_str(payload.get("step")),
            file_path=optional_str(payload.get("file")),
        )

    return build_topic_command(action, optional_str(payload.get("topic")))
