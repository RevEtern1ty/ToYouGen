const topicSelect = document.getElementById("topicSelect");
const refreshTopicsButton = document.getElementById("refreshTopicsButton");
const useSelectedTopicButton = document.getElementById("useSelectedTopicButton");
const activeTopicText = document.getElementById("activeTopicText");
const topicStatusText = document.getElementById("topicStatusText");
const headerActiveTopicText = document.getElementById("headerActiveTopicText");
const headerTopicStatusText = document.getElementById("headerTopicStatusText");
const activeTopicHint = document.getElementById("activeTopicHint");
const newTopicInput = document.getElementById("newTopicInput");
const overwriteTopicCheckbox = document.getElementById("overwriteTopicCheckbox");
const createTopicButton = document.getElementById("createTopicButton");
const productSelect = document.getElementById("productSelect");
const artifactPathInput = document.getElementById("artifactPathInput");
const deleteStepSelect = document.getElementById("deleteStepSelect");
const deleteDryRunCheckbox = document.getElementById("deleteDryRunCheckbox");
const deleteForceCheckbox = document.getElementById("deleteForceCheckbox");
const commandButtons = Array.from(document.querySelectorAll(".command-button"));
const activeTopicButtons = Array.from(document.querySelectorAll(".requires-active-topic"));
const topicActionButtons = Array.from(document.querySelectorAll("[data-topic-action]"));
const deleteButtons = Array.from(document.querySelectorAll("[data-delete-target]"));
const runModeButtons = Array.from(document.querySelectorAll("[data-run-mode]"));
const clearLogsButton = document.getElementById("clearLogsButton");
const copyLogsButton = document.getElementById("copyLogsButton");
const tabButtons = Array.from(document.querySelectorAll("[data-tab-target]"));
const tabPanels = Array.from(document.querySelectorAll(".tab-panel"));
const statusEl = document.getElementById("status");
const commandTextEl = document.getElementById("commandText");
const returnCodeTextEl = document.getElementById("returnCodeText");
const durationTextEl = document.getElementById("durationText");
const logsEl = document.getElementById("logs");

let deleteSteps = [];

let activeTopic = null;
let topics = [];
let topicsById = new Map();
let isBusy = false;

function setStatus(value) {
  statusEl.className = "status " + value.replace(/\s+/g, "-");
  statusEl.textContent = value;
}

function setBusy(value) {
  isBusy = value;
  updateControls();
}

function updateControls() {
  for (const button of commandButtons) {
    button.disabled = isBusy;
  }

  if (!isBusy) {
    for (const button of activeTopicButtons) {
      button.disabled = !activeTopic;
    }
  }

  activeTopicHint.hidden = Boolean(activeTopic);
}

function setActiveTopic(topic) {
  activeTopic = topic || null;

  if (activeTopic) {
    topicSelect.value = activeTopic;
  }

  updateActiveTopicDisplay();
  updateControls();
}

function updateActiveTopicDisplay() {
  activeTopicText.textContent = activeTopic || "none";

  if (!activeTopic) {
    topicStatusText.textContent = "none";
    headerActiveTopicText.textContent = "none";
    headerTopicStatusText.hidden = true;
    return;
  }

  const topic = topicsById.get(activeTopic);
  const status = topic?.status || "ready";

  topicStatusText.textContent = status;
  headerActiveTopicText.textContent = activeTopic;
  headerTopicStatusText.textContent = status;
  headerTopicStatusText.hidden = false;
}

function activeTopicOrError() {
  if (activeTopic) {
    return activeTopic;
  }

  setLogs("Choose and confirm an active topic first.");
  setStatus("error");
  return null;
}

function setLogs(value) {
  logsEl.textContent = value;
  logsEl.scrollTop = logsEl.scrollHeight;
}

function appendLogs(value) {
  logsEl.textContent = [logsEl.textContent, value].filter(Boolean).join("\n");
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
    `Status: ${statusEl.textContent}`,
    `Command: ${commandTextEl.textContent}`,
    `Return code: ${returnCodeTextEl.textContent}`,
    `Duration: ${durationTextEl.textContent}`,
    "",
    logsEl.textContent
  ].join("\n");
}

function renderDeleteSteps() {
  deleteStepSelect.innerHTML = "";

  if (!deleteSteps.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No steps available";
    option.disabled = true;
    deleteStepSelect.appendChild(option);
    return;
  }

  for (const step of deleteSteps) {
    const option = document.createElement("option");
    option.value = step;
    option.textContent = step;
    deleteStepSelect.appendChild(option);
  }
}

function renderProductOptions(products) {
  if (!Array.isArray(products) || !products.length) {
    return;
  }

  const previousValue = productSelect.value;
  productSelect.innerHTML = "";

  for (const product of products) {
    const option = document.createElement("option");
    option.value = product;
    option.textContent = product;
    productSelect.appendChild(option);
  }

  if (products.includes(previousValue)) {
    productSelect.value = previousValue;
  }
}

async function loadContract() {
  try {
    const response = await fetch("/api/contract");
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Could not load UI contract.");
    }

    renderProductOptions(data.products);
    deleteSteps = Array.isArray(data.delete_steps) ? data.delete_steps : [];
    renderDeleteSteps();
    return true;
  } catch (error) {
    setLogs(`Could not load UI contract:\n${error}`);
    setStatus("error");
    return false;
  }
}

function activateTab(targetId) {
  for (const button of tabButtons) {
    const isActive = button.dataset.tabTarget === targetId;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-selected", String(isActive));
  }

  for (const panel of tabPanels) {
    panel.hidden = panel.id !== targetId;
  }
}

async function loadTopics() {
  const previousSelection = topicSelect.value;

  try {
    const response = await fetch("/api/topics");
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Could not load topics.");
    }

    topics = Array.isArray(data.topics) ? data.topics : [];
    topicsById = new Map(topics.map((topic) => [topic.id, topic]));
    renderTopicOptions(previousSelection);

    if (activeTopic && !topicsById.has(activeTopic)) {
      setActiveTopic(null);
    } else {
      updateActiveTopicDisplay();
      updateControls();
    }

    return true;
  } catch (error) {
    topicSelect.innerHTML = '<option value="">Could not load topics</option>';
    setLogs(`Could not load topics:\n${error}`);
    setStatus("error");
    updateActiveTopicDisplay();
    updateControls();
    return false;
  }
}

function renderTopicOptions(previousSelection) {
  topicSelect.innerHTML = "";

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = topics.length ? "Choose a topic" : "No topics found";
  topicSelect.appendChild(placeholder);

  for (const topic of topics) {
    const option = document.createElement("option");
    option.value = topic.id;
    option.textContent = `${topic.id} [${topic.status || "ready"}] ${topic.title || ""}`.trim();
    topicSelect.appendChild(option);
  }

  if (activeTopic && topicsById.has(activeTopic)) {
    topicSelect.value = activeTopic;
  } else if (previousSelection && topicsById.has(previousSelection)) {
    topicSelect.value = previousSelection;
  }
}

async function runUiCommand(payload, options = {}) {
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
    const success = response.ok && Boolean(result.success);

    setCommandSummary(result.command, result.returncode, result.duration_sec);
    setLogs(formatCommandOutput(result));
    setStatus(success ? "success" : "error");

    if (success && options.refreshTopics) {
      await loadTopics();
    }

    return { ...result, success };
  } catch (error) {
    setCommandSummary("request failed", "n/a", null);
    setLogs(String(error));
    setStatus("error");
    return { success: false, error: String(error) };
  } finally {
    setBusy(false);
  }
}

function formatCommandOutput(result) {
  const lines = [];

  if (result.error) {
    lines.push(`Error: ${result.error}`);
  }

  lines.push(`Command: ${result.command || "(unknown)"}`);
  lines.push(`Python executable: ${result.python_executable || "(unknown)"}`);
  lines.push(`Used venv: ${result.used_venv === true ? "true" : "false"}`);
  lines.push(`Working directory: ${result.cwd || "(unknown)"}`);
  lines.push(`Return code: ${result.returncode === null || result.returncode === undefined ? "n/a" : result.returncode}`);
  lines.push("");

  if ("stdout" in result || "stderr" in result) {
    lines.push("STDOUT:");
    lines.push(result.stdout || "(empty)");
    lines.push("");
    lines.push("STDERR:");
    lines.push(result.stderr || "(empty)");
  } else {
    lines.push(result.output || "(no output)");
  }

  return lines.join("\n").trim();
}

function validateArtifactPathInput(value) {
  const raw = value.trim();

  if (!raw) {
    return { valid: false, message: "Artifact path is required." };
  }

  if (/^[A-Za-z]:/.test(raw)) {
    return { valid: false, message: "Artifact path must not include a drive letter." };
  }

  if (raw.startsWith("/") || raw.startsWith("\\")) {
    return { valid: false, message: "Artifact path must be relative." };
  }

  const normalized = raw.replaceAll("\\", "/");
  const parts = normalized.split("/").filter(Boolean);

  if (parts.includes("..")) {
    return { valid: false, message: "Artifact path must not contain '..'." };
  }

  return { valid: true, path: parts.join("/") };
}

function confirmDelete(target, topic) {
  if (deleteDryRunCheckbox.checked) {
    return true;
  }

  if (target === "output") {
    return window.confirm(`Delete output for '${topic}'?`);
  }

  if (target === "data") {
    return window.confirm(`Delete data for '${topic}'?`);
  }

  if (target === "topic") {
    return window.confirm(`Delete full topic '${topic}'?`);
  }

  return true;
}

function buildDeletePayload(target, topic) {
  const dryRun = deleteDryRunCheckbox.checked;
  const payload = {
    action: "delete_explicit",
    target,
    topic,
    dryRun
  };

  if (target === "topic" || target === "data" || target === "output") {
    payload.yes = !dryRun;
  }

  if (target === "artifact") {
    const artifactPath = validateArtifactPathInput(artifactPathInput.value);

    if (!artifactPath.valid) {
      return { error: artifactPath.message };
    }

    payload.path = artifactPath.path;
    payload.force = deleteForceCheckbox.checked;
  }

  if (target === "step") {
    payload.step = deleteStepSelect.value;
    payload.force = deleteForceCheckbox.checked;
  }

  return { payload };
}

refreshTopicsButton.addEventListener("click", async () => {
  const loaded = await loadTopics();

  if (loaded) {
    setCommandSummary("none", "n/a", null);
    setLogs("Topics refreshed.");
    setStatus("success");
  }
});

useSelectedTopicButton.addEventListener("click", () => {
  const topic = topicSelect.value.trim();

  if (!topic) {
    setLogs("Select an existing topic first.");
    setStatus("error");
    return;
  }

  setActiveTopic(topic);
  setCommandSummary("none", "n/a", null);
  setLogs(`Active topic set to "${topic}".`);
  setStatus("success");
});

createTopicButton.addEventListener("click", async () => {
  const newTopic = newTopicInput.value.trim();
  const overwrite = overwriteTopicCheckbox.checked;

  if (!newTopic) {
    setLogs("New topic name is required.");
    setStatus("error");
    return;
  }

  const result = await runUiCommand(
    { action: "init", topic: newTopic, overwrite },
    { refreshTopics: true }
  );

  if (result.success) {
    setActiveTopic(newTopic);
    newTopicInput.value = "";
    appendLogs(`Active topic set to "${newTopic}".`);
  }
});

for (const button of topicActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.topicAction;

    if (action === "list") {
      await runUiCommand({ action }, { refreshTopics: true });
      return;
    }

    const topic = activeTopicOrError();
    if (!topic) {
      return;
    }

    if (action === "delete" && !window.confirm(`Delete topic '${topic}'?`)) {
      return;
    }

    const payload = action === "delete"
      ? { action: "delete_explicit", target: "topic", topic, yes: true }
      : { action, topic };
    const result = await runUiCommand(
      payload,
      { refreshTopics: action === "delete" }
    );

    if (result.success && action === "delete") {
      setActiveTopic(null);
      appendLogs(`Active topic "${topic}" deleted. Choose and confirm another active topic.`);
    }
  });
}

for (const button of deleteButtons) {
  button.addEventListener("click", async () => {
    const topic = activeTopicOrError();
    const target = button.dataset.deleteTarget;

    if (!topic) {
      return;
    }

    if (!confirmDelete(target, topic)) {
      return;
    }

    const built = buildDeletePayload(target, topic);

    if (built.error) {
      setCommandSummary("none", "n/a", null);
      setLogs(built.error);
      setStatus("error");
      return;
    }

    const result = await runUiCommand(
      built.payload,
      { refreshTopics: target === "topic" }
    );

    if (result.success && target === "topic" && !deleteDryRunCheckbox.checked) {
      setActiveTopic(null);
      appendLogs(`Active topic "${topic}" deleted. Choose and confirm another active topic.`);
    }
  });
}

for (const button of runModeButtons) {
  button.addEventListener("click", async () => {
    const topic = activeTopicOrError();
    const mode = button.dataset.runMode;
    const product = productSelect.value;

    if (!topic) {
      return;
    }

    await runUiCommand({ action: "run", topic, mode, product });
  });
}

for (const button of tabButtons) {
  button.addEventListener("click", () => {
    activateTab(button.dataset.tabTarget);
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

renderDeleteSteps();
updateControls();
loadContract();
loadTopics();
