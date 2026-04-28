from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parents[1]
TOPICS_FILE = BASE_DIR / "topics.yaml"

ALLOWED_MODES = {
    "dry-run": ["--dry-run"],
    "mock": ["--mock"],
}


HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ToYouGen </title>
  <style>
    :root {
      color-scheme: light;
      font-family: Arial, Helvetica, sans-serif;
      background: #f6f7f9;
      color: #17202a;
    }

    body {
      margin: 0;
    }

    main {
      max-width: 920px;
      margin: 0 auto;
      padding: 32px 20px;
    }

    h1 {
      margin: 0 0 24px;
      font-size: 28px;
      font-weight: 700;
    }

    .panel {
      background: #ffffff;
      border: 1px solid #d7dce2;
      border-radius: 8px;
      padding: 20px;
      margin-bottom: 18px;
    }

    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
    }

    label {
      display: block;
      font-size: 13px;
      font-weight: 700;
      margin-bottom: 6px;
    }

    select,
    input[type="text"] {
      width: 100%;
      box-sizing: border-box;
      border: 1px solid #b7c0ca;
      border-radius: 6px;
      padding: 10px 12px;
      font-size: 15px;
      background: #ffffff;
      color: #17202a;
    }

    fieldset {
      border: 1px solid #d7dce2;
      border-radius: 8px;
      margin: 18px 0 0;
      padding: 14px 16px;
    }

    legend {
      font-size: 13px;
      font-weight: 700;
      padding: 0 6px;
    }

    .mode-row {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
    }

    .mode {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      border: 1px solid #cbd3dc;
      border-radius: 8px;
      padding: 10px 12px;
      min-height: 22px;
      background: #fbfcfd;
      font-weight: 600;
    }

    .mode.disabled {
      color: #8a1f11;
      background: #fff2ef;
      border-color: #efb9ad;
    }

    .actions {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-top: 18px;
    }

    button {
      border: 0;
      border-radius: 6px;
      padding: 11px 16px;
      font-size: 15px;
      font-weight: 700;
      color: #ffffff;
      background: #2563eb;
      cursor: pointer;
    }

    button:disabled {
      cursor: wait;
      background: #8aa8ec;
    }

    .status {
      font-weight: 700;
    }

    .status.not-started { color: #5b6570; }
    .status.running { color: #9a5b00; }
    .status.success { color: #0f7a3a; }
    .status.error { color: #b42318; }

    pre {
      min-height: 300px;
      margin: 0;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
      background: #101820;
      color: #e8edf2;
      border-radius: 8px;
      padding: 16px;
      font-size: 13px;
      line-height: 1.45;
    }
  </style>
</head>
<body>
  <main>
    <h1>ToYouGen Test UI</h1>

    <section class="panel">
      <div class="grid">
        <div>
          <label for="topicSelect">Select topic</label>
          <select id="topicSelect">
            <option value="">Loading topics...</option>
          </select>
        </div>
        <div>
          <label for="topicInput">Or type topic name</label>
          <input id="topicInput" type="text" placeholder="example_topic">
        </div>
      </div>

      <fieldset>
        <legend>Mode</legend>
        <div class="mode-row">
          <label class="mode"><input type="radio" name="mode" value="dry-run" checked> dry-run</label>
          <label class="mode"><input type="radio" name="mode" value="mock"> mock</label>
          <label class="mode disabled"><input type="radio" name="mode" value="prod" disabled> real/prod unsafe disabled</label>
        </div>
      </fieldset>

      <div class="actions">
        <button id="runButton" type="button">Run pipeline command</button>
        <span>Status: <span id="status" class="status not-started">not started</span></span>
      </div>
    </section>

    <section class="panel">
      <pre id="logs">Command output will appear here.</pre>
    </section>
  </main>

  <script>
    const topicSelect = document.getElementById("topicSelect");
    const topicInput = document.getElementById("topicInput");
    const runButton = document.getElementById("runButton");
    const statusEl = document.getElementById("status");
    const logsEl = document.getElementById("logs");

    function setStatus(value) {
      statusEl.className = "status " + value.replace(" ", "-");
      statusEl.textContent = value;
    }

    async function loadTopics() {
      try {
        const response = await fetch("/api/topics");
        const data = await response.json();
        topicSelect.innerHTML = '<option value="">Choose a topic</option>';

        for (const topic of data.topics) {
          const option = document.createElement("option");
          option.value = topic.id;
          option.textContent = `${topic.id} [${topic.status}] ${topic.title || ""}`.trim();
          topicSelect.appendChild(option);
        }
      } catch (error) {
        topicSelect.innerHTML = '<option value="">Could not load topics</option>';
        logsEl.textContent = String(error);
        setStatus("error");
      }
    }

    runButton.addEventListener("click", async () => {
      const typedTopic = topicInput.value.trim();
      const selectedTopic = topicSelect.value.trim();
      const topic = typedTopic || selectedTopic;
      const mode = document.querySelector('input[name="mode"]:checked').value;

      if (!topic) {
        logsEl.textContent = "Choose or type a topic first.";
        setStatus("error");
        return;
      }

      runButton.disabled = true;
      setStatus("running");
      logsEl.textContent = "Running...";

      try {
        const response = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ topic, mode })
        });
        const result = await response.json();
        logsEl.textContent = [
          "$ " + result.command,
          "",
          result.output || "(no output)"
        ].join("\\n");
        setStatus(result.success ? "success" : "error");
      } catch (error) {
        logsEl.textContent = String(error);
        setStatus("error");
      } finally {
        runButton.disabled = false;
      }
    });

    loadTopics();
  </script>
</body>
</html>
"""


class UIHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/":
            self.send_text(HTML, content_type="text/html; charset=utf-8")
            return

        if path == "/api/topics":
            self.send_json({"topics": load_topics()})
            return

        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        if path != "/api/run":
            self.send_error(404, "Not found")
            return

        payload = self.read_json()
        topic = str(payload.get("topic", "")).strip()
        mode = str(payload.get("mode", "")).strip()

        if not topic:
            self.send_json({"success": False, "output": "Topic is required.", "command": ""}, status=400)
            return

        if mode not in ALLOWED_MODES:
            self.send_json(
                {
                    "success": False,
                    "output": "Only dry-run and mock modes are enabled in this UI prototype.",
                    "command": "",
                },
                status=400,
            )
            return

        self.send_json(run_pipeline_command(topic, mode))

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}

        return data if isinstance(data, dict) else {}

    def send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_text(self, text: str, *, content_type: str, status: int = 200) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        print(f"[ui] {self.address_string()} - {format % args}")


def load_topics() -> list[dict[str, str]]:
    if not TOPICS_FILE.exists():
        return []

    raw = load_topics_file()
    if not isinstance(raw, dict):
        return []

    topics = []
    for topic_id, data in raw.items():
        entry = data if isinstance(data, dict) else {}
        topics.append(
            {
                "id": str(topic_id),
                "title": str(entry.get("title", "")),
                "status": str(entry.get("status", "")),
            }
        )

    return topics


def load_topics_file() -> dict:
    text = TOPICS_FILE.read_text(encoding="utf-8")

    try:
        import yaml
    except ModuleNotFoundError:
        return parse_simple_topics_yaml(text)

    return yaml.safe_load(text) or {}


def parse_simple_topics_yaml(text: str) -> dict:
    topics: dict[str, dict[str, str]] = {}
    current_topic: str | None = None

    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue

        if not line.startswith((" ", "\t")) and line.rstrip().endswith(":"):
            current_topic = line.strip()[:-1]
            topics[current_topic] = {}
            continue

        if current_topic and ":" in line:
            key, value = line.split(":", 1)
            topics[current_topic][key.strip()] = value.strip().strip("'\"")

    return topics


def run_pipeline_command(topic: str, mode: str) -> dict:
    if mode not in ALLOWED_MODES:
        return {
            "success": False,
            "output": "Only dry-run and mock modes are enabled in this UI prototype.",
            "command": "",
        }

    command = [sys.executable, "-m", "cli.main", "run", topic, *ALLOWED_MODES[mode]]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    completed = subprocess.run(
        command,
        cwd=BASE_DIR,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        env=env,
        timeout=600,
    )
    output = "".join([completed.stdout, completed.stderr])

    return {
        "success": completed.returncode == 0,
        "returncode": completed.returncode,
        "command": format_command(command),
        "output": output,
    }


def format_command(command: list[str]) -> str:
    return " ".join(f'"{part}"' if " " in part else part for part in command)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local ToYouGen test UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8765, type=int)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    server = ThreadingHTTPServer((args.host, args.port), UIHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"ToYouGen test UI running at {url}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping UI server.")
    finally:
        server.server_close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
