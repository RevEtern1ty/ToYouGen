"""Start the real demo twice and check the visitor's work survives both launches."""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Iterator
from urllib.request import Request, urlopen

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
    with urlopen(request, timeout=15) as response:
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
