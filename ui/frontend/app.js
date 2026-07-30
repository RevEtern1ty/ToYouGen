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
const exportPackageDirInput = document.getElementById("exportPackageDirInput");
const exportPackageProfileSelect = document.getElementById("exportPackageProfileSelect");
const exportPackageAllowMissingCheckbox = document.getElementById("exportPackageAllowMissingCheckbox");
const exportPackageOverwriteCheckbox = document.getElementById("exportPackageOverwriteCheckbox");
const thumbnailSourceInput = document.getElementById("thumbnailSourceInput");
const packagePathInput = document.getElementById("packagePathInput");
const packageDirInput = document.getElementById("packageDirInput");
const packageTargetTopicInput = document.getElementById("packageTargetTopicInput");
const packageIncludeOutputCheckbox = document.getElementById("packageIncludeOutputCheckbox");
const productSelect = document.getElementById("productSelect");
const runFromStepSelect = document.getElementById("runFromStepSelect");
const runUntilStepSelect = document.getElementById("runUntilStepSelect");
const artifactPathInput = document.getElementById("artifactPathInput");
const regenerateArtifactSelect = document.getElementById("regenerateArtifactSelect");
const revisionSelect = document.getElementById("revisionSelect");
const editableSourceInput = document.getElementById("editableSourceInput");
const editableArtifactEditor = document.getElementById("editableArtifactEditor");
const promptPurposeSelect = document.getElementById("promptPurposeSelect");
const promptRevisionSelect = document.getElementById("promptRevisionSelect");
const promptFileInput = document.getElementById("promptFileInput");
const promptTemplateEditor = document.getElementById("promptTemplateEditor");
const configKeyInput = document.getElementById("configKeyInput");
const configValueInput = document.getElementById("configValueInput");
const jobIdInput = document.getElementById("jobIdInput");
const jobLimitInput = document.getElementById("jobLimitInput");
const jobStreamSelect = document.getElementById("jobStreamSelect");
const jobTailInput = document.getElementById("jobTailInput");
const jobFollowLogsCheckbox = document.getElementById("jobFollowLogsCheckbox");
const maintenanceStepSelect = document.getElementById("maintenanceStepSelect");
const maintenanceArtifactSelect = document.getElementById("maintenanceArtifactSelect");
const deleteStepSelect = document.getElementById("deleteStepSelect");
const deleteDryRunCheckbox = document.getElementById("deleteDryRunCheckbox");
const deleteForceCheckbox = document.getElementById("deleteForceCheckbox");
const commandButtons = Array.from(document.querySelectorAll(".command-button"));
const activeTopicButtons = Array.from(document.querySelectorAll(".requires-active-topic"));
const topicActionButtons = Array.from(document.querySelectorAll("[data-topic-action]"));
const diagnosticActionButtons = Array.from(document.querySelectorAll("[data-diagnostic-action]"));
const exportPackageActionButtons = Array.from(document.querySelectorAll("[data-export-package-action]"));
const packageActionButtons = Array.from(document.querySelectorAll("[data-package-action]"));
const deleteButtons = Array.from(document.querySelectorAll("[data-delete-target]"));
const jobActionButtons = Array.from(document.querySelectorAll("[data-job-action]"));
const maintenanceActionButtons = Array.from(document.querySelectorAll("[data-maintenance-action]"));
const queueActionButtons = Array.from(document.querySelectorAll("[data-queue-action]"));
const runModeButtons = Array.from(document.querySelectorAll("[data-run-mode]"));
const stateActionButtons = Array.from(document.querySelectorAll("[data-state-action]"));
const clearLogsButton = document.getElementById("clearLogsButton");
const copyLogsButton = document.getElementById("copyLogsButton");
const tabButtons = Array.from(document.querySelectorAll("[data-tab-target]"));
const tabPanels = Array.from(document.querySelectorAll(".tab-panel"));
const statusEl = document.getElementById("status");
const commandTextEl = document.getElementById("commandText");
const returnCodeTextEl = document.getElementById("returnCodeText");
const durationTextEl = document.getElementById("durationText");
const logsEl = document.getElementById("logs");
const topicSummaryEl = document.getElementById("topicSummary");
const stateSummaryEl = document.getElementById("stateSummary");
const jobSummaryEl = document.getElementById("jobSummary");
const maintenanceSummaryEl = document.getElementById("maintenanceSummary");

let deleteSteps = [];
let runSteps = [];
let artifactKeys = [];
let promptPurposes = [];
let exportPackageProfiles = [];
let jobStreams = [];
let jobFollowTimer = null;
let jobFollowRequestInFlight = false;
const terminalJobStatuses = new Set(["succeeded", "failed", "timed_out", "cancelled", "lost"]);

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

function setStateSummary(lines) {
  const text = Array.isArray(lines) ? lines.join("\n") : String(lines || "");
  stateSummaryEl.textContent = text || "No state report loaded.";
  stateSummaryEl.scrollTop = 0;
}

function setTopicSummary(lines) {
  const text = Array.isArray(lines) ? lines.join("\n") : String(lines || "");
  topicSummaryEl.textContent = text || "No publish/package report loaded.";
  topicSummaryEl.scrollTop = 0;
}

function setJobSummary(lines) {
  const text = Array.isArray(lines) ? lines.join("\n") : String(lines || "");
  jobSummaryEl.textContent = text || "No job report loaded.";
  jobSummaryEl.scrollTop = 0;
}

function setMaintenanceSummary(lines) {
  const text = Array.isArray(lines) ? lines.join("\n") : String(lines || "");
  maintenanceSummaryEl.textContent = text || "No maintenance command run.";
  maintenanceSummaryEl.scrollTop = 0;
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

function renderMaintenanceStepOptions() {
  maintenanceStepSelect.innerHTML = "";

  if (!deleteSteps.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No steps available";
    option.disabled = true;
    maintenanceStepSelect.appendChild(option);
    return;
  }

  for (const step of deleteSteps) {
    const option = document.createElement("option");
    option.value = step;
    option.textContent = step;
    maintenanceStepSelect.appendChild(option);
  }
}

function renderRunSteps() {
  renderOptionalStepSelect(runFromStepSelect, "Start", runSteps);
  renderOptionalStepSelect(runUntilStepSelect, "Finish", runSteps);
}

function renderArtifactOptions() {
  regenerateArtifactSelect.innerHTML = "";
  resetRevisionOptions();

  if (!artifactKeys.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No artifacts available";
    option.disabled = true;
    regenerateArtifactSelect.appendChild(option);
    return;
  }

  for (const key of artifactKeys) {
    const option = document.createElement("option");
    option.value = key;
    option.textContent = key;
    regenerateArtifactSelect.appendChild(option);
  }

  if (artifactKeys.includes("script_path")) {
    regenerateArtifactSelect.value = "script_path";
  }

  renderMaintenanceArtifactOptions();
}

function renderMaintenanceArtifactOptions() {
  maintenanceArtifactSelect.innerHTML = "";

  if (!artifactKeys.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No artifacts available";
    option.disabled = true;
    maintenanceArtifactSelect.appendChild(option);
    return;
  }

  for (const key of artifactKeys) {
    const option = document.createElement("option");
    option.value = key;
    option.textContent = key;
    maintenanceArtifactSelect.appendChild(option);
  }

  if (artifactKeys.includes("script_path")) {
    maintenanceArtifactSelect.value = "script_path";
  }
}

function resetRevisionOptions() {
  revisionSelect.innerHTML = "";
  const option = document.createElement("option");
  option.value = "";
  option.textContent = "Load history first";
  revisionSelect.appendChild(option);
}

function populateRevisionOptions(revisions) {
  revisionSelect.innerHTML = "";

  if (!revisions.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No revisions";
    revisionSelect.appendChild(option);
    return;
  }

  for (const revision of revisions) {
    const option = document.createElement("option");
    option.value = revision.revision_id || "";
    const stamp = revision.timestamp || "unknown time";
    const state = revision.state || "unknown";
    const event = revision.event || "event";
    const sha = String(revision.sha256 || "").slice(0, 8);
    option.textContent = `${stamp} | ${event}/${state} | ${sha}`;
    revisionSelect.appendChild(option);
  }
}

function renderPromptPurposeOptions() {
  promptPurposeSelect.innerHTML = "";
  resetPromptRevisionOptions();

  if (!promptPurposes.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No prompts available";
    promptPurposeSelect.appendChild(option);
    return;
  }

  for (const purpose of promptPurposes) {
    const option = document.createElement("option");
    option.value = purpose;
    option.textContent = purpose;
    promptPurposeSelect.appendChild(option);
  }

  if (promptPurposes.includes("outline")) {
    promptPurposeSelect.value = "outline";
  }
}

function resetPromptRevisionOptions() {
  promptRevisionSelect.innerHTML = "";
  const option = document.createElement("option");
  option.value = "";
  option.textContent = "Load prompt history first";
  promptRevisionSelect.appendChild(option);
}

function populatePromptRevisionOptions(revisions) {
  promptRevisionSelect.innerHTML = "";

  if (!revisions.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No prompt revisions";
    promptRevisionSelect.appendChild(option);
    return;
  }

  for (const revision of revisions) {
    const option = document.createElement("option");
    option.value = revision.revision_id || "";
    const stamp = revision.timestamp || "unknown time";
    const event = revision.event || "event";
    const sha = String(revision.sha256 || "").slice(0, 8);
    option.textContent = `${stamp} | ${event} | ${sha}`;
    promptRevisionSelect.appendChild(option);
  }
}

function renderOptionalStepSelect(select, label, steps) {
  select.innerHTML = "";

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = `${label}: full pipeline`;
  select.appendChild(placeholder);

  for (const step of steps) {
    const option = document.createElement("option");
    option.value = step;
    option.textContent = step;
    select.appendChild(option);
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

function renderExportPackageProfileOptions() {
  exportPackageProfileSelect.innerHTML = "";

  if (!exportPackageProfiles.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No profiles available";
    exportPackageProfileSelect.appendChild(option);
    return;
  }

  for (const profile of exportPackageProfiles) {
    const option = document.createElement("option");
    option.value = profile;
    option.textContent = profile;
    exportPackageProfileSelect.appendChild(option);
  }

  if (exportPackageProfiles.includes("youtube")) {
    exportPackageProfileSelect.value = "youtube";
  }
}

function renderJobStreamOptions() {
  const previousValue = jobStreamSelect.value;
  jobStreamSelect.innerHTML = "";

  const streams = jobStreams.length ? jobStreams : ["all"];
  for (const stream of streams) {
    const option = document.createElement("option");
    option.value = stream;
    option.textContent = stream;
    jobStreamSelect.appendChild(option);
  }

  if (streams.includes(previousValue)) {
    jobStreamSelect.value = previousValue;
  } else if (streams.includes("all")) {
    jobStreamSelect.value = "all";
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
    runSteps = Array.isArray(data.run_steps) ? data.run_steps : [];
    renderRunSteps();
    deleteSteps = Array.isArray(data.delete_steps) ? data.delete_steps : [];
    renderDeleteSteps();
    renderMaintenanceStepOptions();
    artifactKeys = Array.isArray(data.artifact_keys) ? data.artifact_keys : [];
    renderArtifactOptions();
    promptPurposes = Array.isArray(data.prompt_purposes) ? data.prompt_purposes : [];
    renderPromptPurposeOptions();
    exportPackageProfiles = Array.isArray(data.export_package_profiles)
      ? data.export_package_profiles
      : [];
    renderExportPackageProfileOptions();
    jobStreams = Array.isArray(data.job_streams) ? data.job_streams : [];
    renderJobStreamOptions();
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
  lines.push(`Job id: ${result.job_id || "(not recorded)"}`);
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

function parseJsonStdout(result) {
  const raw = String(result.stdout || "").trim();

  if (!raw) {
    return null;
  }

  try {
    return JSON.parse(raw);
  } catch (error) {
    return null;
  }
}

function renderStateReport(action, report) {
  if (!report) {
    setStateSummary("Command did not return a JSON report.");
    return;
  }

  if (action === "artifact_tree") {
    renderArtifactTree(report);
    return;
  }

  if (action === "artifact_current") {
    renderArtifactInventory(report);
    return;
  }

  if (action === "artifact_stale") {
    renderArtifactStale(report);
    return;
  }

  if (action === "artifact_history") {
    renderArtifactHistory(report);
    return;
  }

  if (action === "artifact_restore_draft" || action === "artifact_restore_approved") {
    renderArtifactRestore(report);
    return;
  }

  if (action === "artifact_diff_approved") {
    renderEditableDiff(report);
    return;
  }

  if (
    action === "artifact_import_draft" ||
    action === "artifact_save_draft_text" ||
    action === "artifact_approve" ||
    action === "artifact_publish_approved"
  ) {
    renderEditableAction(report);
    return;
  }

  if (action === "thumbnail_attach") {
    renderThumbnailAction(report);
    return;
  }

  if (action === "prompt_history") {
    renderPromptHistory(report);
    return;
  }

  if (action === "prompt_validate") {
    renderPromptValidation(report);
    return;
  }

  if (action === "prompt_diff") {
    renderPromptDiff(report);
    return;
  }

  if (
    action === "prompt_save_text" ||
    action === "prompt_import_file" ||
    action === "prompt_export" ||
    action === "prompt_restore"
  ) {
    renderPromptAction(report);
    return;
  }

  if (action === "config_get") {
    renderConfigGetReport(report);
    return;
  }

  if (action === "config_validate") {
    renderConfigReport(report);
    return;
  }

  if (action === "config_set") {
    renderConfigSetReport(report);
    return;
  }

  if (action === "regenerate_plan") {
    renderRegenerationPlan(report);
    return;
  }

  renderQualityReport(report);
}

function renderArtifactTree(report) {
  const steps = Array.isArray(report.steps) ? report.steps : [];
  const artifactCount = steps.reduce((total, step) => {
    return total + (Array.isArray(step.produces) ? step.produces.length : 0);
  }, 0);
  const lines = [
    `Artifact tree | product=${report.product || "unknown"}`,
    `Steps: ${steps.length}`,
    `Produced artifacts: ${artifactCount}`,
    ""
  ];

  for (const step of steps) {
    const produced = Array.isArray(step.produces)
      ? step.produces.map((item) => `${item.key}->${item.path}`).join(", ")
      : "";
    lines.push(`${step.name}: ${produced || "no outputs"}`);
  }

  setStateSummary(lines);
}

function renderArtifactInventory(report) {
  const artifacts = Array.isArray(report.artifacts) ? report.artifacts : [];
  const current = artifacts.filter((item) => item.status === "complete" && item.fresh).length;
  const stale = artifacts.filter((item) => item.status === "complete" && item.stale).length;
  const incomplete = artifacts.filter((item) => item.status === "incomplete").length;
  const missing = artifacts.filter((item) => item.status === "missing").length;
  const freshness = report.freshness || {};
  const lines = [
    `Artifacts | topic=${report.topic || "unknown"} | product=${report.product || "unknown"}`,
    `Provenance matches: ${freshness.provenance_matches === true ? "true" : "false"}`,
    `Current: ${current}`,
    `Stale: ${stale}`,
    `Incomplete: ${incomplete}`,
    `Missing: ${missing}`,
    ""
  ];

  for (const item of artifacts) {
    const label = item.status === "complete" && item.fresh ? "current" : (item.stale ? "stale" : item.status);
    lines.push(`${label.padEnd(10)} ${item.key} -> ${item.path}`);
    if (item.reason) {
      lines.push(`  ${item.reason}`);
    }
  }

  setStateSummary(lines);
}

function renderArtifactStale(report) {
  const lines = [
    `Stale artifacts | topic=${report.topic || "unknown"} | product=${report.product || "unknown"}`,
    `Provenance matches: ${report.freshness?.provenance_matches === true ? "true" : "false"}`,
    ""
  ];

  for (const section of ["stale", "incomplete", "missing"]) {
    const items = Array.isArray(report[section]) ? report[section] : [];
    lines.push(`${section}: ${items.length}`);
    for (const item of items) {
      lines.push(`- ${item.key} -> ${item.path}`);
      if (item.reason) {
        lines.push(`  ${item.reason}`);
      }
    }
  }

  setStateSummary(lines);
}

function renderArtifactHistory(report) {
  const revisions = Array.isArray(report.revisions) ? report.revisions : [];
  populateRevisionOptions(revisions);
  const lines = [
    `Artifact revisions | topic=${report.topic || "unknown"} | key=${report.key || "unknown"}`,
    `Revisions: ${revisions.length}`,
    ""
  ];

  for (const revision of revisions) {
    const marker = revision.content_exists === true ? "present" : "missing";
    const sha = String(revision.sha256 || "").slice(0, 12);
    lines.push(
      `${revision.revision_id || "unknown"} | ${revision.event || "event"} | ` +
      `${revision.state || "state"} | ${marker} | ${sha}`
    );
  }

  setStateSummary(lines);
}

function renderArtifactRestore(report) {
  const revision = report.revision || {};
  setStateSummary([
    `Artifact restore | topic=${report.topic || "unknown"} | key=${report.key || "unknown"}`,
    `State: ${report.state || "unknown"}`,
    `Restored from: ${report.restored_from || "unknown"}`,
    `Path: ${report.path || "unknown"}`,
    `New revision: ${revision.revision_id || "unknown"}`
  ]);
}

function renderEditableAction(report) {
  const revision = report.revision || {};
  const lines = [
    `Editable artifact | topic=${report.topic || "unknown"} | key=${report.key || "unknown"}`,
    `State/source: ${report.state || report.source || "unknown"}`,
    `Path: ${report.path || "unknown"}`,
    `Revision: ${revision.revision_id || "unknown"}`
  ];

  const downstream = report.downstream_regeneration || null;
  if (downstream) {
    lines.push("");
    lines.push(`Downstream regeneration | product=${downstream.product || "unknown"}`);
    lines.push(`Required: ${downstream.requires_regeneration === true ? "true" : "false"}`);
    if (downstream.no_op === true) {
      lines.push("No downstream steps need rebuilding for this product.");
    } else {
      const steps = Array.isArray(downstream.downstream_steps)
        ? downstream.downstream_steps
        : [];
      lines.push(`Start step: ${downstream.start_step || "unknown"}`);
      lines.push(`Steps: ${steps.join(", ") || "unknown"}`);
      lines.push("");
      lines.push("Next actions:");
      lines.push(`1. Plan Downstream with ${report.key || "this artifact"} selected.`);
      lines.push("2. Run Downstream if the plan matches the intended rebuild scope.");
      if (Array.isArray(downstream.plan_command_tail)) {
        lines.push(`Plan CLI: python -m cli.main ${downstream.plan_command_tail.join(" ")}`);
      }
      if (Array.isArray(downstream.run_command_tail)) {
        lines.push(`Run CLI: python -m cli.main ${downstream.run_command_tail.join(" ")}`);
      }
    }
  }

  setStateSummary(lines);
}

function renderEditableDiff(report) {
  const diff = Array.isArray(report.diff) ? report.diff : [];
  const lines = [
    `Editable diff | topic=${report.topic || "unknown"} | key=${report.key || "unknown"}`,
    `From: ${report.from || "unknown"} | To: ${report.to || "unknown"}`,
    `Different: ${report.different === true ? "true" : "false"}`,
    ""
  ];
  lines.push(...diff.slice(0, 80));
  if (diff.length > 80) {
    lines.push(`... ${diff.length - 80} more lines`);
  }
  setStateSummary(lines);
}

function renderPromptHistory(report) {
  const revisions = Array.isArray(report.revisions) ? report.revisions : [];
  populatePromptRevisionOptions(revisions);
  const lines = [
    `Prompt revisions | topic=${report.topic || "unknown"} | purpose=${report.purpose || "unknown"}`,
    `Revisions: ${revisions.length}`,
    ""
  ];

  for (const revision of revisions) {
    const marker = revision.content_exists === true ? "present" : "missing";
    const sha = String(revision.sha256 || "").slice(0, 12);
    lines.push(`${revision.revision_id || "unknown"} | ${revision.event || "event"} | ${marker} | ${sha}`);
  }

  setStateSummary(lines);
}

function renderPromptAction(report) {
  const revision = report.revision || {};
  const lines = [
    `Prompt template | topic=${report.topic || "unknown"} | purpose=${report.purpose || "unknown"}`,
    `Path: ${report.path || "unknown"}`
  ];

  if (report.source) {
    lines.push(`Source: ${report.source}`);
  }
  if (report.restored_from) {
    lines.push(`Restored from: ${report.restored_from}`);
  }
  if (revision.revision_id) {
    lines.push(`Revision: ${revision.revision_id}`);
  }

  setStateSummary(lines);
}

function renderPromptValidation(report) {
  const templates = Array.isArray(report.templates) ? report.templates : [];
  const lines = [
    `Prompt validation | topic=${report.topic || "unknown"}`,
    `OK: ${report.ok === true ? "true" : "false"}`,
    `Templates: ${templates.length}`,
    ""
  ];

  for (const template of templates) {
    const state = template.exists === true ? "active" : "fallback";
    const status = template.ok === true ? "ok" : "error";
    lines.push(`${template.purpose || "unknown"}: ${status} (${state})`);
    if (Array.isArray(template.variables) && template.variables.length) {
      lines.push(`  variables: ${template.variables.join(", ")}`);
    }
    for (const warning of Array.isArray(template.warnings) ? template.warnings : []) {
      lines.push(`  warning: ${warning}`);
    }
    for (const error of Array.isArray(template.errors) ? template.errors : []) {
      lines.push(`  error: ${error}`);
    }
  }

  setStateSummary(lines);
}

function renderPromptDiff(report) {
  const diff = Array.isArray(report.diff) ? report.diff : [];
  const lines = [
    `Prompt diff | topic=${report.topic || "unknown"} | purpose=${report.purpose || "unknown"}`,
    `Active template: ${report.active_exists === true ? "true" : "false"}`,
    `Different: ${report.different === true ? "true" : "false"}`,
    `Path: ${report.active_path || "unknown"}`,
    ""
  ];

  if (!report.active_exists) {
    lines.push("No active template; generation uses the built-in prompt builder.");
  } else {
    lines.push(...diff.slice(0, 100));
    if (diff.length > 100) {
      lines.push(`... ${diff.length - 100} more lines`);
    }
  }

  setStateSummary(lines);
}

function renderQualityReport(report) {
  const summary = report.fact_report?.summary || {};
  const lines = [
    `Quality | topic=${report.topic || "unknown"}`,
    `Passed: ${report.passed === true ? "true" : "false"}`,
    `Strict passed: ${report.strict_passed === true ? "true" : "false"}`,
    `Script: ${report.script?.status || "unknown"}`,
    `Validation: ${report.script_validation?.status || "unknown"} | current=${report.script_validation?.matches_current_script === true ? "true" : "false"}`,
    `Fact report: ${report.fact_report?.status || "unknown"} | current=${report.fact_report?.matches_current_script === true ? "true" : "false"}`,
    ""
  ];

  if (summary.status) {
    lines.push(`Fact-check status: ${summary.status}`);
    lines.push(`Claims: ${summary.claims_checked ?? "n/a"}`);
    lines.push(`Supported: ${summary.supported ?? "n/a"}`);
    lines.push(`Uncertain: ${summary.uncertain ?? "n/a"}`);
    lines.push(`Contradicted: ${summary.contradicted ?? "n/a"}`);
    lines.push(`Not checkable: ${summary.not_checkable ?? "n/a"}`);
    lines.push(`Scope: ${summary.verification_scope || "n/a"}`);
  }

  setStateSummary(lines);
}

function renderThumbnailAction(report) {
  const metadata = report.metadata || {};
  const lines = [
    `Thumbnail attached | topic=${report.topic || "unknown"}`,
    `Artifact: ${report.key || "thumbnail_path"}`,
    `Path: ${report.path || "unknown"}`,
    `Metadata: ${report.metadata_path || "unknown"}`,
    `Source: ${report.source || "unknown"}`
  ];

  if (metadata.width && metadata.height) {
    lines.push(`Image: ${metadata.width}x${metadata.height}`);
  }
  if (metadata.thumbnail_sha256) {
    lines.push(`SHA-256: ${metadata.thumbnail_sha256}`);
  }
  const warnings = Array.isArray(metadata.warnings) ? metadata.warnings : [];
  if (warnings.length) {
    lines.push("");
    lines.push("Warnings:");
    for (const warning of warnings) {
      lines.push(`- ${warning}`);
    }
  }
  lines.push("");
  lines.push("Next action: run Check Publish Readiness to confirm youtube/thumbnail.jpg is packaged.");

  setTopicSummary(lines);
}

function renderExportPackageReport(report) {
  if (!report) {
    setTopicSummary("Export package command did not return a JSON report.");
    return;
  }

  const items = Array.isArray(report.items) ? report.items : [];
  const requiredMissing = Array.isArray(report.required_missing) ? report.required_missing : [];
  const requiredItems = items.filter((item) => item.required === true);
  const optionalItems = items.filter((item) => item.required !== true);
  const summary = exportPackageSummary(report, items);
  const readyLabel = report.publishable === true ? "ready" : "blocked";
  const lines = [
    `Publish package | topic=${report.topic || "unknown"} | profile=${report.profile || "unknown"}`,
    `Status: ${readyLabel}`,
    `Required complete: ${summary.requiredComplete}/${summary.requiredTotal}`,
    `Optional complete: ${summary.optionalComplete}/${summary.optionalTotal}`,
    `All items complete: ${summary.complete}/${summary.total}`,
    ""
  ];

  if (report.output) {
    lines.splice(2, 0, `Output: ${report.output}`);
  }
  if (report.checked_at) {
    lines.splice(3, 0, `Checked: ${report.checked_at}`);
  }
  if (report.output_issue) {
    lines.splice(4, 0, `Output issue: ${report.output_issue}`);
  }
  if (report.path) {
    lines.splice(-2, 0, `Path: ${report.path}`);
  }
  if (report.manifest_path) {
    lines.splice(-2, 0, `Manifest: ${report.manifest_path}`);
  }
  if (report.checklist_path) {
    lines.splice(-2, 0, `Checklist: ${report.checklist_path}`);
  }

  if (requiredMissing.length) {
    lines.push("Missing required:");
    for (const item of requiredMissing) {
      lines.push(`- ${exportPackageItemName(item)}: ${item.status || "unknown"}${item.reason ? ` | ${item.reason}` : ""}`);
    }
    lines.push("");
    lines.push("Next actions:");
    for (const item of requiredMissing) {
      lines.push(`- Produce or repair ${exportPackageItemName(item)} before building a publishable package.`);
    }
    lines.push("");
  } else {
    lines.push("Ready to build a publishable package for this profile.");
    lines.push("");
  }

  appendExportHandoff(lines, report.handoff || null);
  appendExportItemGroup(lines, "Required deliverables", requiredItems);
  appendExportItemGroup(lines, "Optional deliverables", optionalItems);

  setTopicSummary(lines);
}

function exportPackageSummary(report, items) {
  const summary = report.summary || {};
  const requiredItems = items.filter((item) => item.required === true);
  const optionalItems = items.filter((item) => item.required !== true);
  return {
    total: Number.isInteger(summary.total) ? summary.total : items.length,
    complete: Number.isInteger(summary.complete)
      ? summary.complete
      : items.filter((item) => item.status === "complete").length,
    requiredTotal: Number.isInteger(summary.required_total)
      ? summary.required_total
      : requiredItems.length,
    requiredComplete: Number.isInteger(summary.required_complete)
      ? summary.required_complete
      : requiredItems.filter((item) => item.status === "complete").length,
    optionalTotal: Number.isInteger(summary.optional_total)
      ? summary.optional_total
      : optionalItems.length,
    optionalComplete: Number.isInteger(summary.optional_complete)
      ? summary.optional_complete
      : optionalItems.filter((item) => item.status === "complete").length
  };
}

function appendExportItemGroup(lines, title, items) {
  lines.push(`${title}:`);
  if (!items.length) {
    lines.push("- none");
    lines.push("");
    return;
  }

  for (const item of items) {
    const details = [
      item.package_path || "unknown package path",
      exportPackageItemSize(item)
    ].filter(Boolean).join(" | ");
    lines.push(`${String(item.status || "unknown").padEnd(10)} ${exportPackageItemName(item)} -> ${details}`);
    if (item.reason) {
      lines.push(`  reason: ${item.reason}`);
    }
  }
  lines.push("");
}

function appendExportHandoff(lines, handoff) {
  if (!handoff || !Array.isArray(handoff.checklist)) {
    return;
  }

  lines.push("Publish handoff:");
  lines.push(`Ready for upload: ${handoff.ready_for_upload === true ? "true" : "false"}`);
  lines.push(`Operator sign-off required: ${handoff.operator_signoff_required === true ? "true" : "false"}`);

  const thumbnail = handoff.thumbnail_policy || {};
  if (thumbnail.mode) {
    lines.push(`Thumbnail policy: ${thumbnail.mode} | ${thumbnail.status || "unknown"}`);
    if (thumbnail.instructions) {
      lines.push(`Thumbnail: ${thumbnail.instructions}`);
    }
  }

  lines.push("Checklist:");
  for (const item of handoff.checklist) {
    const required = item.required === true ? "required" : "optional";
    const path = item.package_path ? ` | ${item.package_path}` : "";
    lines.push(`${String(item.status || "unknown").padEnd(16)} ${required.padEnd(8)} ${item.label || item.id || "item"}${path}`);
    if (item.instructions) {
      lines.push(`  ${item.instructions}`);
    }
  }
  lines.push("");
}

function exportPackageItemName(item) {
  const label = item.label || item.key || "unknown";
  if (!item.key || item.key === label) {
    return label;
  }
  return `${label} (${item.key})`;
}

function exportPackageItemSize(item) {
  if (Number.isFinite(item.size_bytes)) {
    return formatBytes(item.size_bytes);
  }
  if (Number.isInteger(item.file_count)) {
    return `${item.file_count} files`;
  }
  return "";
}

function formatBytes(value) {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB"];
  let size = bytes / 1024;
  for (const unit of units) {
    if (size < 1024 || unit === "GB") {
      return `${size.toFixed(size < 10 ? 1 : 0)} ${unit}`;
    }
    size /= 1024;
  }
  return `${bytes} B`;
}

function renderJobReport(action, report) {
  if (!report) {
    setJobSummary("Job command did not return a JSON report.");
    return;
  }

  if (action === "list") {
    renderJobList(report);
    return;
  }

  if (action === "logs") {
    renderJobLogs(report);
    return;
  }

  if (action === "retry") {
    renderJobRetry(report);
    return;
  }

  renderJobStatus(report);
}

function renderJobList(report) {
  const jobs = Array.isArray(report.jobs) ? report.jobs : [];
  if (jobs.length && !jobIdInput.value.trim()) {
    jobIdInput.value = jobs[0].id || "";
  }

  const lines = [
    `Jobs | count=${report.count ?? jobs.length}`,
    `Dir: ${report.jobs_dir || "unknown"}`,
    ""
  ];

  for (const job of jobs) {
    lines.push(`${job.id || "unknown"} | ${job.status || "unknown"} | rc=${job.returncode ?? "n/a"}`);
    lines.push(`  ${job.command || ""}`.trimEnd());
  }

  if (!jobs.length) {
    lines.push("No jobs found.");
  }

  setJobSummary(lines);
}

function renderJobStatus(job) {
  setJobSummary([
    `Job: ${job.id || "unknown"}`,
    `Status: ${job.status || "unknown"}`,
    `PID: ${job.pid ?? "n/a"}`,
    `Return code: ${job.returncode ?? "n/a"}`,
    `Started: ${job.started_at || "n/a"}`,
    `Finished: ${job.finished_at || "n/a"}`,
    `Duration: ${job.duration_sec ?? "n/a"}`,
    `Command: ${job.command || ""}`,
    `Cancel: ${job.cancel_message || "none"}`
  ]);
}

function renderJobLogs(report) {
  const job = report.job || {};
  const lines = [
    `Job logs | ${job.id || "unknown"} | status=${job.status || "unknown"}`,
    `Stream: ${report.stream || "unknown"}`,
    `Command: ${job.command || ""}`,
    ""
  ];

  if (report.stream === "all" || report.stream === "stdout") {
    lines.push("STDOUT:");
    lines.push(report.stdout || "(empty)");
    lines.push("");
  }

  if (report.stream === "all" || report.stream === "stderr") {
    lines.push("STDERR:");
    lines.push(report.stderr || "(empty)");
  }

  setJobSummary(lines);
}

function buildJobSnapshotUrl(jobId) {
  const params = new URLSearchParams({
    job_id: jobId,
    stream: jobStreamSelect.value || "all"
  });
  const tail = jobTailInput.value.trim();
  if (tail) {
    params.set("tail", tail);
  }
  return `/api/job-snapshot?${params.toString()}`;
}

async function fetchJobSnapshot(jobId) {
  const response = await fetch(buildJobSnapshotUrl(jobId));
  const report = await response.json();
  if (!response.ok) {
    throw new Error(report.error || "Could not refresh job logs.");
  }
  return report;
}

async function refreshFollowedJobLogs() {
  if (!jobFollowLogsCheckbox.checked || jobFollowRequestInFlight) {
    return;
  }

  const jobId = jobIdInput.value.trim();
  if (!jobId) {
    stopJobFollow();
    setJobSummary("Job id is required for follow logs.");
    return;
  }

  jobFollowRequestInFlight = true;
  try {
    const report = await fetchJobSnapshot(jobId);
    renderJobLogs(report);
    const status = report.job?.status || "";
    if (terminalJobStatuses.has(status)) {
      stopJobFollow();
    }
  } catch (error) {
    stopJobFollow();
    setJobSummary(`Could not refresh job logs:\n${error}`);
  } finally {
    jobFollowRequestInFlight = false;
  }
}

function startJobFollow() {
  stopJobFollow(false);
  if (!jobIdOrError()) {
    jobFollowLogsCheckbox.checked = false;
    return;
  }
  jobFollowLogsCheckbox.checked = true;
  refreshFollowedJobLogs();
  jobFollowTimer = window.setInterval(refreshFollowedJobLogs, 2000);
}

function stopJobFollow(updateCheckbox = true) {
  if (jobFollowTimer !== null) {
    window.clearInterval(jobFollowTimer);
    jobFollowTimer = null;
  }
  if (updateCheckbox) {
    jobFollowLogsCheckbox.checked = false;
  }
}

function renderJobRetry(report) {
  const original = report.retry_of || {};
  const retried = report.retried_job || {};
  const lines = [
    `Job retry | original=${original.id || "unknown"} | new=${retried.id || "unknown"}`,
    `Status: ${retried.status || "unknown"}`,
    `Return code: ${retried.returncode ?? "n/a"}`,
    `Command: ${retried.command || report.command || ""}`,
    ""
  ];

  if (report.stdout) {
    lines.push("STDOUT:");
    lines.push(report.stdout);
    lines.push("");
  }
  if (report.stderr) {
    lines.push("STDERR:");
    lines.push(report.stderr);
  }
  if (!report.stdout && !report.stderr) {
    lines.push("No output captured for the retried job.");
  }
  if (retried.id) {
    jobIdInput.value = retried.id;
  }

  setJobSummary(lines);
}

function renderMaintenanceResult(action, payload, result) {
  const lines = [
    `Maintenance | action=${action || "unknown"}`,
    `Topic: ${payload.topic || "unknown"}`,
    `Product: ${payload.product || "n/a"}`,
    `Step: ${payload.step || "n/a"}`,
    `Artifact: ${payload.artifactKey || "n/a"}`,
    `Success: ${result.success === true ? "true" : "false"}`,
    `Return code: ${result.returncode ?? "n/a"}`,
    `Job id: ${result.job_id || "n/a"}`,
    ""
  ];

  const stdout = String(result.stdout || "").trim();
  const stderr = String(result.stderr || "").trim();
  if (stdout) {
    lines.push("STDOUT:");
    lines.push(stdout);
    lines.push("");
  }
  if (stderr) {
    lines.push("STDERR:");
    lines.push(stderr);
  }

  setMaintenanceSummary(lines);
}

function renderQueueResult(action, payload, result) {
  const lines = [
    `Queue | action=${action || "unknown"}`,
    `Topic: ${payload.topic || "n/a"}`,
    `Product: ${payload.product || "n/a"}`,
    `Mock: ${payload.mock === false ? "false" : "true"}`,
    `Success: ${result.success === true ? "true" : "false"}`,
    `Return code: ${result.returncode ?? "n/a"}`,
    `Job id: ${result.job_id || "n/a"}`,
    ""
  ];

  const stdout = String(result.stdout || "").trim();
  const stderr = String(result.stderr || "").trim();
  if (stdout) {
    lines.push("STDOUT:");
    lines.push(stdout);
    lines.push("");
  }
  if (stderr) {
    lines.push("STDERR:");
    lines.push(stderr);
  }

  setMaintenanceSummary(lines);
}

function renderDiagnosticResult(action, result) {
  const report = parseJsonStdout(result);

  if (action === "doctor" && report) {
    const checks = Array.isArray(report.checks) ? report.checks : [];
    const lines = [
      `Doctor | ok=${report.ok === true ? "true" : "false"} | strict=${report.strict === true ? "true" : "false"}`,
      `Python: ${report.python_executable || "unknown"}`,
      ""
    ];
    for (const check of checks) {
      lines.push(`${check.status || "unknown"} | ${check.name || "check"}: ${check.message || ""}`);
      if (check.remediation) {
        lines.push(`  fix: ${check.remediation}`);
      }
    }
    setStateSummary(lines);
    return;
  }

  const lines = [
    `Diagnostic | action=${action || "unknown"}`,
    `Success: ${result.success === true ? "true" : "false"}`,
    `Return code: ${result.returncode ?? "n/a"}`,
    `Job id: ${result.job_id || "n/a"}`,
    ""
  ];
  const stdout = String(result.stdout || "").trim();
  const stderr = String(result.stderr || "").trim();
  if (stdout) {
    lines.push("STDOUT:");
    lines.push(stdout);
    lines.push("");
  }
  if (stderr) {
    lines.push("STDERR:");
    lines.push(stderr);
  }

  setStateSummary(lines);
}

function renderConfigReport(report) {
  const config = report.config || {};
  const generation = config.script?.generation || {};
  const pipeline = config.pipeline || {};
  const lines = [
    `Config | topic=${report.topic || "unknown"}`,
    `Valid: ${report.ok === true ? "true" : "false"}`,
    ""
  ];

  if (report.ok === true) {
    lines.push(`Text provider: ${generation.provider || "unknown"}`);
    lines.push(`Model: ${generation.model || "unknown"}`);
    lines.push(`Endpoint: ${generation.endpoint || "unknown"}`);
    lines.push(`Fail fast: ${pipeline.fail_fast === true ? "true" : "false"}`);
    lines.push(`Retry count: ${pipeline.retry_count ?? "n/a"}`);
    lines.push(`Step timeout: ${pipeline.step_timeout_sec ?? "n/a"}s`);
  } else {
    const errors = Array.isArray(report.errors) ? report.errors : [];
    lines.push("Errors:");
    for (const error of errors) {
      lines.push(`- ${error}`);
    }
  }

  setStateSummary(lines);
}

function renderConfigGetReport(report) {
  const config = report.config || {};
  const generation = config.script?.generation || {};
  const pipeline = config.pipeline || {};
  const lines = [
    `Effective config | topic=${report.topic || "unknown"}`,
    `Text provider: ${generation.provider || "unknown"}`,
    `Model: ${generation.model || "unknown"}`,
    `Endpoint: ${generation.endpoint || "unknown"}`,
    `Fail fast: ${pipeline.fail_fast === true ? "true" : "false"}`,
    `Retry count: ${pipeline.retry_count ?? "n/a"}`,
    `Step timeout: ${pipeline.step_timeout_sec ?? "n/a"}s`,
    "",
    JSON.stringify(config, null, 2)
  ];

  setStateSummary(lines);
}

function renderConfigSetReport(report) {
  const lines = [
    `Config update | topic=${report.topic || "unknown"}`,
    `OK: ${report.ok === true ? "true" : "false"}`,
    `Key: ${report.key || "unknown"}`,
    `Value: ${JSON.stringify(report.value)}`,
    `Path: ${report.path || "unknown"}`
  ];

  if (report.ok !== true) {
    const errors = Array.isArray(report.errors) ? report.errors : [];
    lines.push("");
    lines.push("Errors:");
    for (const error of errors) {
      lines.push(`- ${error}`);
    }
    setStateSummary(lines);
    return;
  }

  const pipeline = report.config?.pipeline || {};
  if (Object.keys(pipeline).length) {
    lines.push("");
    lines.push(`Fail fast: ${pipeline.fail_fast === true ? "true" : "false"}`);
    lines.push(`Retry count: ${pipeline.retry_count ?? "n/a"}`);
    lines.push(`Step timeout: ${pipeline.step_timeout_sec ?? "n/a"}s`);
  }

  setStateSummary(lines);
}

function renderRegenerationPlan(report) {
  const downstream = Array.isArray(report.downstream_steps) ? report.downstream_steps : [];
  const cleanSteps = Array.isArray(report.clean_steps) ? report.clean_steps : [];
  const lines = [
    `Regeneration plan | topic=${report.topic || "unknown"} | product=${report.product || "unknown"}`,
    `Artifact: ${report.artifact_key || "unknown"} -> ${report.artifact_path || "unknown"}`,
    `Producer: ${report.producer_step || "unknown"}`,
    `Start step: ${report.start_step || "none"}`,
    `No-op: ${report.no_op === true ? "true" : "false"}`,
    "",
    `Clean steps: ${cleanSteps.length}`,
    ...cleanSteps.map((step) => `- ${step}`),
    "",
    `Downstream steps: ${downstream.length}`,
    ...downstream.map((step) => `- ${step}`)
  ];

  setStateSummary(lines);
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

function validateRelativeFileInput(value, label = "Source file") {
  const raw = value.trim();

  if (!raw) {
    return { valid: false, message: `${label} is required.` };
  }

  if (/^[A-Za-z]:/.test(raw)) {
    return { valid: false, message: `${label} must not include a drive letter.` };
  }

  if (raw.startsWith("/") || raw.startsWith("\\")) {
    return { valid: false, message: `${label} must be relative.` };
  }

  const normalized = raw.replaceAll("\\", "/");
  const parts = normalized.split("/").filter(Boolean);

  if (parts.includes("..")) {
    return { valid: false, message: `${label} must not contain '..'.` };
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

function jobIdOrError() {
  const jobId = jobIdInput.value.trim();
  if (jobId) {
    return jobId;
  }

  setCommandSummary("none", "n/a", null);
  setLogs("Job id is required.");
  setStatus("error");
  return null;
}

function confirmMaintenance(action, topic) {
  if (action === "clean_all") {
    return window.confirm(`Clean all output for '${topic}'?`);
  }

  if (action === "clean_step") {
    return window.confirm(`Clean step '${maintenanceStepSelect.value}' for '${topic}'?`);
  }

  if (action === "update_step") {
    return window.confirm(`Run mock update from step '${maintenanceStepSelect.value}' for '${topic}'?`);
  }

  if (action === "update_file") {
    return window.confirm(`Run mock update for artifact '${maintenanceArtifactSelect.value}' in '${topic}'?`);
  }

  return true;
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

for (const button of diagnosticActionButtons) {
  button.addEventListener("click", async () => {
    const diagnosticAction = button.dataset.diagnosticAction;
    const product = productSelect.value;
    const payload = {
      action: "diagnostic",
      diagnosticAction,
      product,
      json: diagnosticAction === "doctor"
    };

    if (diagnosticAction === "inspect") {
      const topic = activeTopicOrError();
      if (!topic) {
        return;
      }
      payload.topic = topic;
    }

    const result = await runUiCommand(payload);
    renderDiagnosticResult(diagnosticAction, result);
  });
}

for (const button of exportPackageActionButtons) {
  button.addEventListener("click", async () => {
    const topic = activeTopicOrError();
    if (!topic) {
      return;
    }

    const packageAction = button.dataset.exportPackageAction || "package";

    const profile = exportPackageProfileSelect.value;
    if (!profile) {
      setCommandSummary("none", "n/a", null);
      setLogs("Publish profile is required.");
      setStatus("error");
      return;
    }

    const payload = {
      action: "export_package",
      packageAction,
      topic,
      profile,
      allowMissing: exportPackageAllowMissingCheckbox.checked || packageAction === "readiness",
      json: true
    };

    if (packageAction === "package") {
      const rawDir = exportPackageDirInput.value.trim() || `output/exports/${topic}`;
      const packageDir = validateRelativeFileInput(rawDir, "Publish package dir");
      if (!packageDir.valid) {
        setCommandSummary("none", "n/a", null);
        setLogs(packageDir.message);
        setStatus("error");
        return;
      }

      if (
        exportPackageOverwriteCheckbox.checked &&
        !window.confirm(`Overwrite publish package '${packageDir.path}'?`)
      ) {
        return;
      }

      payload.dir = packageDir.path;
      payload.yes = exportPackageOverwriteCheckbox.checked;
    }

    const result = await runUiCommand(payload);

    renderExportPackageReport(parseJsonStdout(result));
  });
}

for (const button of packageActionButtons) {
  button.addEventListener("click", async () => {
    const packageAction = button.dataset.packageAction;
    const packagePath = validateRelativeFileInput(packagePathInput.value, "Package file");
    const targetTopic = packageTargetTopicInput.value.trim();
    const payload = {
      action: "topic_package",
      packageAction,
      json: true
    };

    if (packageAction === "export" || packageAction === "backup") {
      const topic = activeTopicOrError();
      if (!topic) {
        return;
      }
      payload.topic = topic;
      payload.includeOutput = packageIncludeOutputCheckbox.checked;
      if (packageAction === "export") {
        if (!packagePath.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(packagePath.message);
          setStatus("error");
          return;
        }
        payload.file = packagePath.path;
      } else {
        const backupDir = validateRelativeFileInput(packageDirInput.value || "output/.topic_backups", "Backup dir");
        if (!backupDir.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(backupDir.message);
          setStatus("error");
          return;
        }
        payload.dir = backupDir.path;
      }
    } else {
      if (!packagePath.valid) {
        setCommandSummary("none", "n/a", null);
        setLogs(packagePath.message);
        setStatus("error");
        return;
      }
      payload.file = packagePath.path;
      if (targetTopic) {
        payload.topic = targetTopic;
      }
      if (packageAction === "restore") {
        if (!window.confirm(`Restore topic package '${packagePath.path}'${targetTopic ? ` to '${targetTopic}'` : ""}?`)) {
          return;
        }
        payload.yes = true;
      }
    }

    await runUiCommand(payload, { refreshTopics: packageAction === "import" || packageAction === "restore" });
  });
}

jobFollowLogsCheckbox.addEventListener("change", () => {
  if (jobFollowLogsCheckbox.checked) {
    startJobFollow();
  } else {
    stopJobFollow();
  }
});

for (const button of jobActionButtons) {
  button.addEventListener("click", async () => {
    const jobAction = button.dataset.jobAction;
    const payload = {
      action: "job_report",
      jobAction,
      json: true
    };
    if (jobAction !== "logs") {
      stopJobFollow();
    }

    if (jobAction === "list") {
      payload.limit = jobLimitInput.value.trim() || "20";
    } else {
      const jobId = jobIdOrError();
      if (!jobId) {
        return;
      }

      payload.jobId = jobId;
      if (jobAction === "logs") {
        payload.stream = jobStreamSelect.value;
        if (jobTailInput.value.trim()) {
          payload.tail = jobTailInput.value.trim();
        }
        if (jobFollowLogsCheckbox.checked) {
          startJobFollow();
          return;
        }
      }

      if (jobAction === "cancel" && !window.confirm(`Cancel job '${jobId}'?`)) {
        return;
      }

      if (jobAction === "retry") {
        if (!window.confirm(`Retry job '${jobId}'?`)) {
          return;
        }
        payload.yes = true;
      }
    }

    const result = await runUiCommand(payload);
    renderJobReport(jobAction, parseJsonStdout(result));
  });
}

for (const button of maintenanceActionButtons) {
  button.addEventListener("click", async () => {
    const maintenanceAction = button.dataset.maintenanceAction;
    const topic = activeTopicOrError();
    if (!topic) {
      return;
    }

    if (!confirmMaintenance(maintenanceAction, topic)) {
      return;
    }

    const payload = {
      action: "maintenance",
      maintenanceAction,
      topic,
      product: productSelect.value,
      mock: true
    };

    if (maintenanceAction.includes("step")) {
      payload.step = maintenanceStepSelect.value;
    }

    if (maintenanceAction.includes("artifact") || maintenanceAction === "update_file") {
      payload.artifactKey = maintenanceArtifactSelect.value;
    }

    const result = await runUiCommand(payload);
    renderMaintenanceResult(maintenanceAction, payload, result);
  });
}

for (const button of queueActionButtons) {
  button.addEventListener("click", async () => {
    const queueAction = button.dataset.queueAction;
    const product = productSelect.value;
    const payload = {
      action: "queue",
      queueAction,
      product,
      mock: true
    };

    if (queueAction === "add") {
      const topic = activeTopicOrError();
      if (!topic) {
        return;
      }
      payload.topic = topic;
    }

    if (queueAction === "run" && !window.confirm("Run queued topics in mock mode?")) {
      return;
    }

    if (queueAction === "clear" && !window.confirm("Clear the topic queue?")) {
      return;
    }

    const result = await runUiCommand(payload);
    renderQueueResult(queueAction, payload, result);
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

    await runUiCommand({
      action: "run",
      topic,
      mode,
      product,
      fromStep: runFromStepSelect.value,
      untilStep: runUntilStepSelect.value
    });
  });
}

regenerateArtifactSelect.addEventListener("change", resetRevisionOptions);
promptPurposeSelect.addEventListener("change", resetPromptRevisionOptions);

for (const button of stateActionButtons) {
  button.addEventListener("click", async () => {
    const stateAction = button.dataset.stateAction;
    const product = productSelect.value;
    let payload = null;

    if (stateAction === "artifact_tree") {
      payload = {
        action: "artifact_report",
        artifactAction: "tree",
        product,
        json: true
      };
    } else {
      const topic = activeTopicOrError();
      if (!topic) {
        return;
      }

      if (stateAction === "config_get" || stateAction === "config_validate") {
        payload = {
          action: "config_report",
          configAction: stateAction === "config_get" ? "get" : "validate",
          topic,
          json: true
        };
      } else if (stateAction === "config_set") {
        const key = configKeyInput.value.trim();
        const value = configValueInput.value.trim();

        if (!key || !value) {
          setCommandSummary("none", "n/a", null);
          setLogs("Config key and value are required.");
          setStatus("error");
          return;
        }

        if (!window.confirm(`Set '${key}' for '${topic}'?`)) {
          return;
        }

        payload = {
          action: "config_report",
          configAction: "set",
          topic,
          key,
          value,
          json: true
        };
      } else if (stateAction === "quality_report" || stateAction === "quality_strict") {
        payload = {
          action: "quality_report",
          topic,
          json: true,
          strict: stateAction === "quality_strict"
        };
      } else if (stateAction === "artifact_import_draft") {
        const artifactKey = regenerateArtifactSelect.value;
        const sourceFile = validateRelativeFileInput(editableSourceInput.value);
        if (!artifactKey || !sourceFile.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(!artifactKey ? "Choose an artifact first." : sourceFile.message);
          setStatus("error");
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "import",
          topic,
          artifactKey,
          state: "draft",
          file: sourceFile.path,
          json: true
        };
      } else if (stateAction === "artifact_save_draft_text") {
        const artifactKey = regenerateArtifactSelect.value;
        const content = editableArtifactEditor.value;
        if (!artifactKey || !content.trim()) {
          setCommandSummary("none", "n/a", null);
          setLogs(!artifactKey ? "Choose an artifact first." : "Artifact draft text is empty.");
          setStatus("error");
          return;
        }

        payload = {
          action: "artifact_inline_import",
          topic,
          artifactKey,
          state: "draft",
          content
        };
      } else if (stateAction === "artifact_approve") {
        const artifactKey = regenerateArtifactSelect.value;
        if (!artifactKey) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact first.");
          setStatus("error");
          return;
        }

        if (!window.confirm(`Approve draft '${artifactKey}' for '${topic}'?`)) {
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "approve",
          topic,
          artifactKey,
          json: true
        };
      } else if (stateAction === "artifact_diff_approved") {
        const artifactKey = regenerateArtifactSelect.value;
        if (!artifactKey) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact first.");
          setStatus("error");
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "diff",
          topic,
          artifactKey,
          fromSource: "legacy",
          toSource: "approved",
          json: true
        };
      } else if (stateAction === "artifact_publish_approved") {
        const artifactKey = regenerateArtifactSelect.value;
        if (!artifactKey) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact first.");
          setStatus("error");
          return;
        }

        if (!window.confirm(`Publish approved '${artifactKey}' for '${topic}'?`)) {
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "publish",
          topic,
          artifactKey,
          state: "approved",
          product,
          json: true
        };
      } else if (stateAction === "thumbnail_attach") {
        const sourceFile = validateRelativeFileInput(thumbnailSourceInput.value, "Thumbnail source");
        if (!sourceFile.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(sourceFile.message);
          setStatus("error");
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "thumbnail",
          topic,
          file: sourceFile.path,
          json: true
        };
      } else if (stateAction === "prompt_save_text") {
        const purpose = promptPurposeSelect.value;
        const content = promptTemplateEditor.value;
        if (!purpose || !content.trim()) {
          setCommandSummary("none", "n/a", null);
          setLogs(!purpose ? "Choose a prompt first." : "Prompt template text is empty.");
          setStatus("error");
          return;
        }

        payload = {
          action: "prompt_inline_import",
          topic,
          purpose,
          content
        };
      } else if (stateAction === "prompt_validate" || stateAction === "prompt_diff") {
        const purpose = promptPurposeSelect.value;
        if (!purpose) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose a prompt first.");
          setStatus("error");
          return;
        }

        payload = {
          action: "prompt_report",
          promptAction: stateAction === "prompt_validate" ? "validate" : "diff",
          topic,
          purpose,
          json: true
        };
      } else if (stateAction === "prompt_history") {
        const purpose = promptPurposeSelect.value;
        if (!purpose) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose a prompt first.");
          setStatus("error");
          return;
        }

        payload = {
          action: "prompt_report",
          promptAction: "history",
          topic,
          purpose,
          json: true
        };
      } else if (stateAction === "prompt_import_file") {
        const purpose = promptPurposeSelect.value;
        const sourceFile = validateRelativeFileInput(promptFileInput.value, "Prompt file");
        if (!purpose || !sourceFile.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(!purpose ? "Choose a prompt first." : sourceFile.message);
          setStatus("error");
          return;
        }

        payload = {
          action: "prompt_report",
          promptAction: "import",
          topic,
          purpose,
          file: sourceFile.path,
          json: true
        };
      } else if (stateAction === "prompt_export") {
        const purpose = promptPurposeSelect.value;
        const rawFile = promptFileInput.value || `output/prompts/${topic}_${purpose}.txt`;
        const exportFile = validateRelativeFileInput(rawFile, "Prompt file");
        if (!purpose || !exportFile.valid) {
          setCommandSummary("none", "n/a", null);
          setLogs(!purpose ? "Choose a prompt first." : exportFile.message);
          setStatus("error");
          return;
        }

        payload = {
          action: "prompt_report",
          promptAction: "export",
          topic,
          purpose,
          file: exportFile.path,
          json: true
        };
      } else if (stateAction === "prompt_restore") {
        const purpose = promptPurposeSelect.value;
        const revisionId = promptRevisionSelect.value;
        if (!purpose || !revisionId) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose a prompt and revision first.");
          setStatus("error");
          return;
        }

        if (!window.confirm(`Restore prompt '${purpose}' revision '${revisionId}' for '${topic}'?`)) {
          return;
        }

        payload = {
          action: "prompt_report",
          promptAction: "restore",
          topic,
          purpose,
          revisionId,
          json: true
        };
      } else if (stateAction === "artifact_history") {
        const artifactKey = regenerateArtifactSelect.value;
        if (!artifactKey) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact first.");
          setStatus("error");
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "history",
          topic,
          artifactKey,
          json: true
        };
      } else if (stateAction === "artifact_restore_draft" || stateAction === "artifact_restore_approved") {
        const artifactKey = regenerateArtifactSelect.value;
        const revisionId = revisionSelect.value;
        const targetState = stateAction === "artifact_restore_draft" ? "draft" : "approved";

        if (!artifactKey || !revisionId) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact and revision first.");
          setStatus("error");
          return;
        }

        if (!window.confirm(`Restore '${revisionId}' to ${targetState} for '${topic}'?`)) {
          return;
        }

        payload = {
          action: "artifact_report",
          artifactAction: "restore",
          topic,
          artifactKey,
          revisionId,
          state: targetState,
          json: true
        };
      } else if (stateAction === "regenerate_plan" || stateAction === "regenerate_run") {
        const artifactKey = regenerateArtifactSelect.value;
        if (!artifactKey) {
          setCommandSummary("none", "n/a", null);
          setLogs("Choose an artifact first.");
          setStatus("error");
          return;
        }

        if (
          stateAction === "regenerate_run" &&
          !window.confirm(`Regenerate downstream outputs from '${artifactKey}' for '${topic}'?`)
        ) {
          return;
        }

        payload = {
          action: "regenerate",
          regenerateAction: "downstream",
          topic,
          artifactKey,
          product,
          mock: true,
          plan: stateAction === "regenerate_plan",
          json: stateAction === "regenerate_plan",
          failFast: stateAction === "regenerate_run" ? true : null
        };
      } else {
        payload = {
          action: "artifact_report",
          artifactAction: stateAction === "artifact_stale" ? "stale" : "current",
          topic,
          product,
          json: true
        };
      }
    }

    const result = await runUiCommand(payload);
    if (stateAction === "regenerate_run") {
      setStateSummary([
        `Regeneration | topic=${payload.topic}`,
        `Artifact: ${payload.artifactKey}`,
        `Product: ${payload.product}`,
        `Success: ${result.success === true ? "true" : "false"}`,
        `Return code: ${result.returncode ?? "n/a"}`
      ]);
      return;
    }

    renderStateReport(stateAction, parseJsonStdout(result));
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
renderMaintenanceStepOptions();
renderRunSteps();
renderArtifactOptions();
renderExportPackageProfileOptions();
renderJobStreamOptions();
setTopicSummary("No publish/package report loaded.");
setStateSummary("No state report loaded.");
setJobSummary("No job report loaded.");
setMaintenanceSummary("No maintenance command run.");
updateControls();
loadContract();
loadTopics();
