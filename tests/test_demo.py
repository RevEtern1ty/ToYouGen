"""Start the real demo twice and check the visitor's work survives both launches."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Iterator
from urllib.request import Request, urlopen

import pytest

from ui.demo import TITLE, TOPIC_ID


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def _launch(home: Path) -> Iterator[str]:
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "TOYOUGEN_RUNTIME_ROOT": str(home / "personal"),
        "PYTHONUTF8": "1",
    }
    # A new interpreter must resolve its storage paths before importing services.
    log = home / "demo.log"
    with log.open("wb") as stream:
        process = subprocess.Popen(
            [sys.executable, "-m", "ui.demo", "--port", "0", "--no-browser"],
            cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 30
            while process.poll() is None and time.monotonic() < deadline:
                output = log.read_text(encoding="utf-8", errors="replace")
                match = re.search(r"running at (http://127\.0\.0\.1:\d+)", output)
                if match:
                    yield match.group(1)
                    return
                time.sleep(0.1)
            raise AssertionError(log.read_text(encoding="utf-8", errors="replace"))
        finally:
            process.terminate()
            process.wait(timeout=10)


def _json(url: str, method: str = "GET", data: dict | None = None) -> dict:
    request = Request(
        url, method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def test_demo_keeps_personal_data_separate_and_preserves_a_saved_draft(tmp_path):
    path = f"/api/topics/{TOPIC_ID}/outline"
    with _launch(tmp_path) as url:
        health = _json(url + "/api/operator/health")
        assert health["demo_topic_id"] == TOPIC_ID
        assert Path(health["runtime_root"]) == (tmp_path / ".toyougen-demo").resolve()
        projects = _json(url + "/api/projects")["projects"]
        assert [project["title"] for project in projects] == [TITLE]
        outline = _json(url + path)
        assert outline["summary"]["revision_count"] == 1
        assert outline["summary"]["approved_revision_id"] is None

        # Use the hash the client actually saw, so an outdated editor cannot overwrite it.
        edited = {**outline["outline"], "title": "The visitor's own title"}
        saved = _json(url + path + "/draft", "PUT", {
            "content": edited,
            "expected_content_sha256": outline["summary"]["content_sha256"],
        })

    with _launch(tmp_path) as url:
        restored = _json(url + path)
        assert restored["outline"] == edited
        assert restored["summary"]["content_sha256"] == saved["current_content_sha256"]
        assert restored["summary"]["revision_count"] == 1
        assert restored["summary"]["approved_revision_id"] is None
        assert not (tmp_path / "personal").exists()


def _wait_for_job(url: str, job: dict) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        status = _json(f"{url}/api/jobs/{job['job_id']}")
        if status["status"] == "SUCCEEDED":
            return
        assert status["status"] in {"QUEUED", "RUNNING"}, status
        time.sleep(0.1)
    pytest.fail(f"Job {job['job_id']} did not finish")


def _prepare_scripts(url: str, topic: str) -> tuple[list[str], str]:
    def post(path: str, **fields) -> dict:
        return _json(topic + path, "POST", fields)

    outline = _json(topic + "outline")
    saved = _json(topic + "outline/draft", "PUT", {
        "content": {**outline["outline"], "title": "Why a bicycle wheel spins"},
        "expected_content_sha256": outline["summary"]["content_sha256"],
    })
    post("outline/approve", expected_current_content_sha256=saved["current_content_sha256"])
    _wait_for_job(url, post("generate/scenes", mock=True))
    scenes = [item["scene_id"] for item in _json(topic + "scenes")["scenes"]]
    assert len(scenes) == 3
    post("scenes/approve-all")
    for scene in scenes:
        _wait_for_job(url, post("regenerate/scene-scripts/" + scene, mock=True))
        script = _json(topic + "scene-scripts/" + scene)
        post(f"scene-scripts/{scene}/approve", revision_id=script["summary"]["active_target_id"])

    post("final-script/assemble")
    final = _json(topic + "final-script")
    revision = post(
        "final-script/approve", revision_id=final["summary"]["active_target_id"]
    )["approved_revision_id"]
    for check in ("validate", "fact-check", "content-quality"):
        job = post(check, artifact_kind="final_script", artifact_id="final_script", revision_id=revision)
        _wait_for_job(url, job)
    return scenes, revision


def _prepare_media(topic: str, scenes: list[str]) -> None:
    def post(path: str, **fields) -> dict:
        return _json(topic + path, "POST", fields)

    # The disposable demo uses the local tone generator and sample images.
    post("audio/generate", mode="selected", scene_ids=scenes)
    for scene in scenes:
        post(f"audio/scenes/{scene}/approve", approved_by="demo-test")
    post("audio/manifest")

    choices = _json(topic + "visuals")["thumbnail_hypotheses"]
    post(
        "visuals/thumbnail/promise-review",
        set_sha256=choices["set_sha256"],
        selected_hypothesis_id=choices["hypotheses"][0]["hypothesis_id"],
        operator_id="demo-test",
        decision="APPROVED",
        notes="Synthetic fixture for an offline rendering test.",
        checklist=[
            {"check_id": key, "acknowledged": True, "note": "Test fixture only."}
            for key in choices["review_checklist"]
        ],
    )
    post("visuals/prompts/generate", scene_ids=scenes)
    visual = post(
        "visuals/generate", scene_ids=scenes, slot_kind="primary", mode="selected", provider="mock"
    )
    for asset in visual["assets"]:
        post(
            f"visuals/scenes/{asset['scene_id']}/slots/primary/approve",
            revision_id=asset["asset_revision_id"], approved_by="demo-test",
        )
    thumbnail = post("visuals/thumbnail/generate", prompt="The bicycle hub", provider="mock")
    post("visuals/thumbnail/approve", revision_id=thumbnail["thumbnail"]["thumbnail_revision_id"])
    post("visuals/manifest")


@pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="The full demo export needs FFmpeg and ffprobe on PATH",
)
def test_demo_renders_and_exports_the_approved_script_without_overrides(tmp_path):
    with _launch(tmp_path) as url:
        topic = f"{url}/api/topics/{TOPIC_ID}/"
        assert _json(topic + "export/readiness")["status"] == "NOT_READY"
        scenes, revision = _prepare_scripts(url, topic)
        _prepare_media(topic, scenes)
        _json(topic + "export/metadata", "PUT", {
            "title": "Why a bicycle wheel spins",
            "description": "A local technical test of video generation.",
            "tags": ["bicycle", "mechanics"],
        })

        # The real encoder must consume the approved media, with no placeholder mode.
        plan = _json(topic + "render/plan", "POST", {"fps": 12})
        job = _json(topic + "render/jobs", "POST", {"fps": 12})
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            jobs = _json(topic + "render")["jobs"]
            current = next(item for item in jobs if item["job_id"] == job["job_id"])
            if current["status"] in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(0.5)
        assert current["status"] == "succeeded", current
        readiness = _json(topic + "export/readiness")
        assert readiness["status"] == "READY", readiness["blockers"]
        _json(topic + "exports", "POST", {"export_id": "demo"})

    # Inspect the actual package after the server exits.
    package = tmp_path / ".toyougen-demo" / "exports" / TOPIC_ID / "demo"
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["approved_revision_ids"]["final_script"] == revision
    for name, digest in manifest["content_hashes"].items():
        assert hashlib.sha256((package / name).read_bytes()).hexdigest() == digest, name
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
        str(package / "video" / "final_video.mp4"),
    ], timeout=30)
    info = json.loads(probe)
    streams = {stream["codec_type"]: stream for stream in info["streams"]}
    assert streams["video"]["codec_name"] == "h264"
    assert (streams["video"]["width"], streams["video"]["height"]) == (1920, 1080)
    assert streams["audio"]["codec_name"] == "aac"
    assert streams["subtitle"]["codec_name"] == "mov_text"
    assert abs(float(info["format"]["duration"]) - plan["total_duration_sec"]) < 0.25
