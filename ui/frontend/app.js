const topicSelect = document.getElementById("topicSelect");
const topicInput = document.getElementById("topicInput");
const productSelect = document.getElementById("productSelect");
const cleanStepSelect = document.getElementById("cleanStepSelect");
const lockStepSelect = document.getElementById("lockStepSelect");
const artifactInput = document.getElementById("artifactInput");
const updateStepSelect = document.getElementById("updateStepSelect");
const updateFileInput = document.getElementById("updateFileInput");
const commandButtons = Array.from(document.querySelectorAll(".command-button"));
const topicActionButtons = Array.from(document.querySelectorAll("[data-topic-action]"));
const runModeButtons = Array.from(document.querySelectorAll("[data-run-mode]"));
const cleanActionButtons = Array.from(document.querySelectorAll("[data-clean-action]"));
const lockActionButtons = Array.from(document.querySelectorAll("[data-lock-action]"));
const updateActionButtons = Array.from(document.querySelectorAll("[data-update-action]"));
const clearLogsButton = document.getElementById("clearLogsButton");
const copyLogsButton = document.getElementById("copyLogsButton");
const statusEl = document.getElementById("status");
const commandTextEl = document.getElementById("commandText");
const returnCodeTextEl = document.getElementById("returnCodeText");
const durationTextEl = document.getElementById("durationText");
const logsEl = document.getElementById("logs");

function setStatus(value) {
  statusEl.className = "status " + value.replace(" ", "-");
  statusEl.textContent = value;
}

function setBusy(isBusy) {
  for (const button of commandButtons) {
    button.disabled = isBusy;
  }
}

function selectedTopic() {
  const typedTopic = topicInput.value.trim();
  const selectedTopicValue = topicSelect.value.trim();
  return typedTopic || selectedTopicValue;
}

function setLogs(value) {
  logsEl.textContent = value;
  logsEl.scrollTop = logsEl.scrollHeight;
}

function setCommandSummary(command, returncode = "n/a", durationSec = null) {
  commandTextEl.textContent = command || "none";
  returnCodeTextEl.textContent = returncode === null || returncode === undefined ? "n/a" : String(returncode);
  durationTextEl.textContent = formatDuration(durationSec);
}

function formatDuration(value) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return "n/a";
  }

  return `${value.toFixed(2)}s`;
}

function logsSnapshot() {
  return [
    `Command: ${commandTextEl.textContent}`,
    `Return code: ${returnCodeTextEl.textContent}`,
    `Duration: ${durationTextEl.textContent}`,
    "",
    logsEl.textContent
  ].join("\n");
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
    setLogs(String(error));
    setStatus("error");
  }
}

async function runUiCommand(payload, refreshTopics = false) {
  setBusy(true);
  setStatus("running");
  setCommandSummary("building command...", "n/a", null);
  setLogs("Running...");

  try {
    const response = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await response.json();
    setCommandSummary(result.command, result.returncode, result.duration_sec);
    setLogs(result.output || "(no output)");
    setStatus(result.success ? "success" : "error");

    if (refreshTopics) {
      await loadTopics();
    }
  } catch (error) {
    setCommandSummary("request failed", "n/a", null);
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

for (const button of topicActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.topicAction;
    const topic = selectedTopic();

    if (action !== "list" && !topic) {
      setLogs("Choose or type a topic first.");
      setStatus("error");
      return;
    }

    if (action === "delete" && !window.confirm(`Delete topic "${topic}"?`)) {
      return;
    }

    await runUiCommand(
      { action, topic },
      action === "list" || action === "init" || action === "delete"
    );
  });
}

for (const button of runModeButtons) {
  button.addEventListener("click", async () => {
    const topic = selectedTopic();
    const mode = button.dataset.runMode;
    const product = productSelect.value;

    if (!topic) {
      setLogs("Choose or type a topic first.");
      setStatus("error");
      return;
    }

    await runUiCommand({ action: "run", topic, mode, product });
  });
}

for (const button of cleanActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.cleanAction;
    const topic = selectedTopic();

    if (!topic) {
      setLogs("Choose or type a topic first.");
      setStatus("error");
      return;
    }

    if (action === "clean-all" && !window.confirm(`Clean all generated artifacts for "${topic}"?`)) {
      return;
    }

    const payload = { action, topic };
    if (action === "clean-step") {
      payload.step = cleanStepSelect.value;
    }

    await runUiCommand(payload);
  });
}

for (const button of lockActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.lockAction;
    const topic = selectedTopic();

    if (!topic) {
      setLogs("Choose or type a topic first.");
      setStatus("error");
      return;
    }

    const payload = { action, topic };
    if (action.endsWith("-step")) {
      payload.step = lockStepSelect.value;
    }
    if (action.endsWith("-artifact")) {
      payload.artifact = artifactInput.value.trim();
    }

    await runUiCommand(payload);
  });
}

for (const button of updateActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.updateAction;
    const topic = selectedTopic();

    if (!topic) {
      setLogs("Choose or type a topic first.");
      setStatus("error");
      return;
    }

    const payload = { action, topic };
    if (action === "update-step") {
      payload.step = updateStepSelect.value;
    }
    if (action === "update-file") {
      payload.file = updateFileInput.value.trim();
    }

    await runUiCommand(payload);
  });
}

clearLogsButton.addEventListener("click", () => {
  setCommandSummary("none", "n/a", null);
  setLogs("");
  setStatus("not started");
});

copyLogsButton.addEventListener("click", async () => {
  const text = logsSnapshot();

  try {
    await navigator.clipboard.writeText(text);
  } catch (error) {
    setLogs([logsEl.textContent, "", `Copy failed: ${error}`].join("\n").trim());
    setStatus("error");
  }
});

loadTopics();
