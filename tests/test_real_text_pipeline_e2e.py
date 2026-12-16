"""Exercise the text pipeline through a controlled provider endpoint."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import yaml

import core.pipeline.pipeline as pipeline
import core.production.content.assemble_script as assemble_script
import core.production.content.fact_check as fact_check
import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scene_scripts as generate_scene_scripts
import core.production.content.generate_scenes as generate_scenes
import core.production.content.script_fact_check.fact_check_script as fact_check_script
import core.production.content.script_fact_check.local_source_loader as local_source_loader
import core.production.content.text_generation.artifact_store as artifact_store
import core.production.content.validate_script as validate_script
import core.production.content.validate_topic as validate_topic
from core.infrastructure.storage import topic_registry
from core.infrastructure.storage.topic_registry import register_topic
from core.production.content.script_integrity import calculate_script_sha256
from core.production.content.text_generation.providers import MockTextProvider


def test_real_text_pipeline_succeeds_through_loopback_http_provider(
    tmp_path,
    monkeypatch,
):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    status_updates = []
    registry_path = tmp_path / "topics.yaml"
    registry_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(topic_registry, "TOPICS_FILE", registry_path)
    register_topic("real_demo", title="Real Provider Demo", status="approved")

    with _local_provider_server() as (endpoint, requests):
        _write_topic_input(data_root, "real_demo", endpoint)
        _patch_text_runtime_roots(data_root, output_root, monkeypatch)
        monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
        monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)
        monkeypatch.setattr(
            pipeline,
            "update_status",
            lambda topic, status: status_updates.append((topic, status)),
        )
        monkeypatch.setattr(
            MockTextProvider,
            "generate_text",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("REAL pipeline must not call MockTextProvider")
            ),
        )

        result = pipeline.run(
            "real_demo",
            mock=False,
            product="text",
            fail_fast=True,
        )

    assert result.is_success()
    assert result.mode == "REAL"
    assert result.text_provider == "local_http"
    assert status_updates == [("real_demo", "processing"), ("real_demo", "done")]
    assert [request["metadata"]["purpose"] for request in requests] == [
        "outline",
        "scene_plan",
        "scene_script",
    ]
    assert all(request["model"] == "contract-model" for request in requests)
    assert all(request["stream"] is False for request in requests)

    topic_output = output_root / "real_demo"
    saved_result = json.loads(
        (topic_output / "pipeline_result.json").read_text(encoding="utf-8")
    )
    assert saved_result["mode"] == "REAL"
    assert saved_result["product"] == "text"
    assert saved_result["text_provider"] == "local_http"
    assert saved_result["topic_status_at_start"] == "approved"

    raw_root = topic_output / "text_generation" / "raw_responses"
    raw_files = [
        next((raw_root / "outline").glob("outline_*.txt")),
        next((raw_root / "scene_plan").glob("scene_plan_*.txt")),
        next((raw_root / "scene_scripts").glob("scene_001_*.txt")),
    ]
    for raw_file in raw_files:
        envelope = json.loads(raw_file.read_text(encoding="utf-8"))
        assert isinstance(envelope["response"], str)

    fact_report = json.loads(
        (topic_output / "script_fact_report.json").read_text(encoding="utf-8")
    )
    assert fact_report["verification_scope"] == "offline_local_sources"
    assert fact_report["internet_verification_performed"] is False
    assert fact_report["script_sha256"] == calculate_script_sha256(
        topic_output / "script.txt"
    )


@contextmanager
def _local_provider_server():
    server = _RecordingHttpServer(("127.0.0.1", 0), _ProviderHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}/api/generate", server.requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _RecordingHttpServer(ThreadingHTTPServer):
    def __init__(self, server_address, handler_class):
        super().__init__(server_address, handler_class)
        self.requests: list[dict] = []


class _ProviderHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(content_length).decode("utf-8"))
        self.server.requests.append(request)

        response_text = json.dumps(
            _structured_response(request["metadata"]["purpose"]),
            ensure_ascii=False,
        )
        body = json.dumps({"response": response_text}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def _structured_response(purpose: str) -> dict:
    if purpose == "outline":
        return {
            "topic": "real_demo",
            "title": "Real Provider Demo",
            "language": "en",
            "target_duration_sec": 120,
            "style": "documentary",
            "sections": [
                {
                    "id": "section_001",
                    "title": "Founding and archive",
                    "purpose": "Explain the documented chronology.",
                    "key_points": [
                        "The Demo Republic was founded in 1901.",
                        "Its first archive opened in 1902.",
                    ],
                    "estimated_duration_sec": 120,
                }
            ],
        }
    if purpose == "scene_plan":
        return {
            "topic": "real_demo",
            "scenes": [
                {
                    "id": "scene_001",
                    "section_id": "section_001",
                    "order": 1,
                    "title": "Founding and archive",
                    "narration_goal": "Present the two documented dates clearly.",
                    "narration": "",
                    "duration_sec_estimate": 120,
                    "visual_summary": "A dated civic archive record.",
                    "mood": "documentary",
                    "image_count": 1,
                    "fact_claim_ids": ["fact_001", "fact_002"],
                    "status": "planned",
                }
            ],
        }
    if purpose == "scene_script":
        narration = (
            "The Demo Republic was founded in 1901. "
            "Its first archive opened in 1902."
        )
        return {
            "id": "scene_001",
            "title": "Founding and archive",
            "narration": narration,
            "word_count": len(narration.split()),
            "estimated_duration_sec": 120,
            "status": "written",
        }
    raise AssertionError(f"Unexpected provider purpose: {purpose}")


def _write_topic_input(data_root: Path, topic: str, endpoint: str) -> None:
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text(
        "title: Real Provider Demo\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text(
        "The Demo Republic was founded in 1901. "
        "Its first archive opened in 1902.",
        encoding="utf-8",
    )
    config = {
        "script": {
            "generation": {
                "provider": "local_http",
                "endpoint": endpoint,
                "model": "contract-model",
                "timeout_sec": 5,
                "temperature": 0.2,
            }
        },
        "pipeline": {"retry_count": 1, "step_timeout_sec": 10},
    }
    (topic_dir / "config.yaml").write_text(
        yaml.safe_dump(config, sort_keys=False),
        encoding="utf-8",
    )


def _patch_text_runtime_roots(
    data_root: Path,
    output_root: Path,
    monkeypatch,
) -> None:
    monkeypatch.setattr(pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(validate_topic, "DATA_DIR", data_root)
    monkeypatch.setattr(fact_check, "DATA_DIR", data_root)
    monkeypatch.setattr(fact_check, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_root)
    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scenes, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scene_scripts, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(validate_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(fact_check_script, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(local_source_loader, "DATA_DIR", data_root)
    monkeypatch.setattr(local_source_loader, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
