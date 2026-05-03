const topicSelect = document.getElementById("topicSelect");
const topicInput = document.getElementById("topicInput");
const productSelect = document.getElementById("productSelect");
const commandButtons = Array.from(document.querySelectorAll("button"));
const topicActionButtons = Array.from(document.querySelectorAll("[data-topic-action]"));
const runModeButtons = Array.from(document.querySelectorAll("[data-run-mode]"));
const statusEl = document.getElementById("status");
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

async function runUiCommand(payload, refreshTopics = false) {
  setBusy(true);
  setStatus("running");
  logsEl.textContent = "Running...";

  try {
    const response = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const result = await response.json();
    logsEl.textContent = [
      "$ " + result.command,
      "",
      result.output || "(no output)"
    ].join("\n");
    setStatus(result.success ? "success" : "error");

    if (refreshTopics) {
      await loadTopics();
    }
  } catch (error) {
    logsEl.textContent = String(error);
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
      logsEl.textContent = "Choose or type a topic first.";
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
      logsEl.textContent = "Choose or type a topic first.";
      setStatus("error");
      return;
    }

    await runUiCommand({ action: "run", topic, mode, product });
  });
}

loadTopics();
