from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from core.service.job_service import job_logs
from ui.backend.command_builder import (
    build_artifact_command,
    build_config_command,
    build_delete_command,
    build_diagnostic_command,
    build_export_package_command,
    build_job_command,
    build_maintenance_command,
    build_prompt_command,
    build_queue_command,
    build_quality_command,
    build_regenerate_command,
    build_run_command,
    build_topic_command,
    build_topic_package_command,
)
from ui.backend.contract import build_ui_contract
from ui.backend.command_runner import run_command
from ui.backend.inline_inputs import (
    write_artifact_inline_input,
    write_prompt_inline_input,
)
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
        parsed = urlparse(self.path)
        path = parsed.path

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

        if path == "/api/job-snapshot":
            if not request_origin_allowed(self.headers):
                error_response(self, "Forbidden origin", status=403)
                return
            try:
                json_response(self, build_job_snapshot(parse_qs(parsed.query)))
            except ValidationError as exc:
                error_response(self, str(exc), status=400)
            return

        error_response(self, "Not found", status=404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        if path not in {"/api/command", "/api/run"}:
            error_response(self, "Not found", status=404)
            return

        if not request_origin_allowed(self.headers):
            error_response(self, "Forbidden origin", status=403)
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


def optional_bool(value: object) -> bool:
    return value is True


def build_job_snapshot(query: dict[str, list[str]]) -> dict:
    job_id = first_query_value(query, "job_id")
    stream = first_query_value(query, "stream") or "all"
    tail_raw = first_query_value(query, "tail")
    tail = None
    if tail_raw:
        try:
            tail = int(tail_raw)
        except ValueError as exc:
            raise ValidationError("Job log tail must be an integer.") from exc
    report = job_logs(job_id, stream=stream, tail=tail)
    return {"success": True, **report}


def first_query_value(query: dict[str, list[str]], key: str) -> str:
    values = query.get(key) or []
    return str(values[0]).strip() if values else ""


def request_origin_allowed(headers) -> bool:
    origin = str(headers.get("Origin", "")).strip()
    if not origin:
        return True

    host = str(headers.get("Host", "")).strip().lower()
    if not host:
        return False

    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"}:
        return False

    return parsed.netloc.lower() == host


def build_command(action: str, payload: dict) -> list[str]:
    if action == "run":
        return build_run_command(
            topic=str(payload.get("topic", "")),
            mode=str(payload.get("mode", "")),
            product=optional_str(payload.get("product")),
            from_step=optional_str(payload.get("fromStep")),
            until_step=optional_str(payload.get("untilStep")),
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

    if action == "topic_package":
        return build_topic_package_command(
            package_action=str(payload.get("packageAction", "")),
            topic=optional_str(payload.get("topic")),
            file_path=optional_str(payload.get("file")),
            directory=optional_str(payload.get("dir")),
            include_output=optional_bool(payload.get("includeOutput")),
            yes=optional_bool(payload.get("yes")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "export_package":
        return build_export_package_command(
            topic=str(payload.get("topic", "")),
            package_action=str(payload.get("packageAction", "package")),
            directory=str(payload.get("dir", "")),
            profile=str(payload.get("profile", "")),
            allow_missing=optional_bool(payload.get("allowMissing")),
            yes=optional_bool(payload.get("yes")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "job_report":
        return build_job_command(
            job_action=str(payload.get("jobAction", "")),
            job_id=optional_str(payload.get("jobId")),
            limit=payload.get("limit"),
            stream=optional_str(payload.get("stream")),
            tail=payload.get("tail"),
            yes=optional_bool(payload.get("yes")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "maintenance":
        return build_maintenance_command(
            maintenance_action=str(payload.get("maintenanceAction", "")),
            topic=str(payload.get("topic", "")),
            product=optional_str(payload.get("product")),
            step=optional_str(payload.get("step")),
            artifact_key=optional_str(payload.get("artifactKey")),
            mock=payload.get("mock") is not False,
        )

    if action == "queue":
        return build_queue_command(
            queue_action=str(payload.get("queueAction", "")),
            topic=optional_str(payload.get("topic")),
            product=optional_str(payload.get("product")),
            mock=payload.get("mock") is not False,
        )

    if action == "diagnostic":
        return build_diagnostic_command(
            diagnostic_action=str(payload.get("diagnosticAction", "")),
            topic=optional_str(payload.get("topic")),
            product=optional_str(payload.get("product")),
            strict=optional_bool(payload.get("strict")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "artifact_report":
        return build_artifact_command(
            artifact_action=str(payload.get("artifactAction", "")),
            topic=optional_str(payload.get("topic")),
            product=optional_str(payload.get("product")),
            artifact_key=optional_str(payload.get("artifactKey")),
            file_path=optional_str(payload.get("file")),
            from_source=optional_str(payload.get("fromSource")),
            revision_id=optional_str(payload.get("revisionId")),
            state=optional_str(payload.get("state")),
            to_source=optional_str(payload.get("toSource")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "artifact_inline_import":
        topic = str(payload.get("topic", ""))
        artifact_key = str(payload.get("artifactKey", ""))
        file_path = write_artifact_inline_input(
            topic,
            artifact_key,
            str(payload.get("content", "")),
        )
        return build_artifact_command(
            artifact_action="import",
            topic=topic,
            artifact_key=artifact_key,
            state=str(payload.get("state", "draft")),
            file_path=file_path,
            json_output=True,
        )

    if action == "prompt_report":
        return build_prompt_command(
            prompt_action=str(payload.get("promptAction", "")),
            topic=str(payload.get("topic", "")),
            purpose=str(payload.get("purpose", "")),
            file_path=optional_str(payload.get("file")),
            revision_id=optional_str(payload.get("revisionId")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "prompt_inline_import":
        topic = str(payload.get("topic", ""))
        purpose = str(payload.get("purpose", ""))
        file_path = write_prompt_inline_input(
            topic,
            purpose,
            str(payload.get("content", "")),
        )
        return build_prompt_command(
            prompt_action="import",
            topic=topic,
            purpose=purpose,
            file_path=file_path,
            json_output=True,
        )

    if action == "quality_report":
        return build_quality_command(
            quality_action="report",
            topic=str(payload.get("topic", "")),
            json_output=optional_bool(payload.get("json")),
            strict=optional_bool(payload.get("strict")),
        )

    if action == "config_report":
        return build_config_command(
            config_action=str(payload.get("configAction", "")),
            topic=str(payload.get("topic", "")),
            key=optional_str(payload.get("key")),
            value=optional_str(payload.get("value")),
            json_output=optional_bool(payload.get("json")),
        )

    if action == "regenerate":
        fail_fast = payload.get("failFast")
        return build_regenerate_command(
            regenerate_action=str(payload.get("regenerateAction", "")),
            topic=str(payload.get("topic", "")),
            artifact_key=str(payload.get("artifactKey", "")),
            product=optional_str(payload.get("product")),
            plan=optional_bool(payload.get("plan")),
            json_output=optional_bool(payload.get("json")),
            mock=payload.get("mock") is not False,
            fail_fast=fail_fast if isinstance(fail_fast, bool) else None,
        )

    return build_topic_command(
        action,
        optional_str(payload.get("topic")),
        overwrite=optional_bool(payload.get("overwrite")),
    )
