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
const cancelJobButton = document.getElementById("cancelJobButton");
const clearLogsButton = document.getElementById("clearLogsButton");
const copyLogsButton = document.getElementById("copyLogsButton");
const tabButtons = Array.from(document.querySelectorAll("[data-tab-target]"));
const tabPanels = Array.from(document.querySelectorAll(".tab-panel"));
const statusEl = document.getElementById("status");
const commandTextEl = document.getElementById("commandText");
const returnCodeTextEl = document.getElementById("returnCodeText");
const durationTextEl = document.getElementById("durationText");
const logsEl = document.getElementById("logs");
const refreshWorkspaceButton = document.getElementById("refreshWorkspaceButton");
const workspaceStatusText = document.getElementById("workspaceStatusText");
const workspaceSummary = document.getElementById("workspaceSummary");
const promptStageSelect = document.getElementById("promptStageSelect");
const promptSystemTemplate = document.getElementById("promptSystemTemplate");
const promptUserTemplate = document.getElementById("promptUserTemplate");
const promptVariablesInput = document.getElementById("promptVariablesInput");
const promptRevisionSelect = document.getElementById("promptRevisionSelect");
const loadPromptButton = document.getElementById("loadPromptButton");
const savePromptButton = document.getElementById("savePromptButton");
const renderPromptButton = document.getElementById("renderPromptButton");
const restorePromptButton = document.getElementById("restorePromptButton");
const promptPreview = document.getElementById("promptPreview");
const artifactKindSelect = document.getElementById("artifactKindSelect");
const artifactItemIdInput = document.getElementById("artifactItemIdInput");
const artifactRevisionSelect = document.getElementById("artifactRevisionSelect");
const artifactCompareRevisionSelect = document.getElementById("artifactCompareRevisionSelect");
const artifactBaseRevisionText = document.getElementById("artifactBaseRevisionText");
const artifactBaseShaText = document.getElementById("artifactBaseShaText");
const artifactEditorStatusText = document.getElementById("artifactEditorStatusText");
const artifactDraftText = document.getElementById("artifactDraftText");
const sceneOrderInput = document.getElementById("sceneOrderInput");
const loadArtifactButton = document.getElementById("loadArtifactButton");
const saveArtifactDraftButton = document.getElementById("saveArtifactDraftButton");
const approveArtifactDraftButton = document.getElementById("approveArtifactDraftButton");
const approveArtifactRevisionButton = document.getElementById("approveArtifactRevisionButton");
const compareArtifactRevisionButton = document.getElementById("compareArtifactRevisionButton");
const restoreArtifactRevisionButton = document.getElementById("restoreArtifactRevisionButton");
const reorderScenesButton = document.getElementById("reorderScenesButton");
const regenerateSceneScriptButton = document.getElementById("regenerateSceneScriptButton");
const artifactComparePreview = document.getElementById("artifactComparePreview");
const refreshQualityButton = document.getElementById("refreshQualityButton");
const exportFormatSelect = document.getElementById("exportFormatSelect");
const exportFinalScriptButton = document.getElementById("exportFinalScriptButton");
const exportVideoPackageButton = document.getElementById("exportVideoPackageButton");
const validateFinalScriptButton = document.getElementById("validateFinalScriptButton");
const factCheckFinalScriptButton = document.getElementById("factCheckFinalScriptButton");
const qualityTargetText = document.getElementById("qualityTargetText");
const qualityValidationText = document.getElementById("qualityValidationText");
const qualityFactCheckText = document.getElementById("qualityFactCheckText");
const qualityPreview = document.getElementById("qualityPreview");
const refreshDiagnosticsButton = document.getElementById("refreshDiagnosticsButton");
const diagnosticsPreview = document.getElementById("diagnosticsPreview");

let deleteSteps = [];

let activeTopic = null;
let topics = [];
let topicsById = new Map();
let isBusy = false;
let workspace = null;
let currentPrompt = null;
let currentArtifactRevision = null;
let currentArtifactDraft = null;
let currentJobId = null;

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
  cancelJobButton.disabled = !currentJobId;
}

function setActiveTopic(topic) {
  activeTopic = topic || null;

  if (activeTopic) {
    topicSelect.value = activeTopic;
    loadWorkspace();
  } else {
    clearWorkspace();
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

function delay(ms) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

async function requestJson(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || `Request failed: ${response.status}`);
  }

  return data;
}

function editorPath(parts) {
  return parts.map((part) => encodeURIComponent(part)).join("/");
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

function clearWorkspace() {
  workspace = null;
  currentPrompt = null;
  currentArtifactRevision = null;
  currentArtifactDraft = null;
  workspaceStatusText.textContent = "No active topic";
  workspaceSummary.innerHTML = "<span>Choose a topic.</span>";
  promptRevisionSelect.innerHTML = "";
  promptSystemTemplate.value = "";
  promptUserTemplate.value = "";
  promptPreview.textContent = "Rendered prompt will appear here.";
  artifactRevisionSelect.innerHTML = "";
  artifactCompareRevisionSelect.innerHTML = "";
  artifactBaseRevisionText.textContent = "none";
  artifactBaseShaText.textContent = "none";
  artifactEditorStatusText.textContent = "idle";
  artifactDraftText.value = "";
  sceneOrderInput.value = "";
  artifactComparePreview.textContent = "Diff will appear here.";
  qualityTargetText.textContent = "none";
  qualityValidationText.textContent = "missing";
  qualityFactCheckText.textContent = "missing";
  qualityPreview.textContent = "Quality reports will appear here.";
  diagnosticsPreview.textContent = "Provider diagnostics will appear here.";
}

async function loadWorkspace() {
  const topic = activeTopicOrError();
  if (!topic) {
    return false;
  }

  try {
    workspace = await requestJson(`/api/topics/${editorPath([topic])}/workspace`);
    renderWorkspace();
    await loadQualityReports({ silent: true });
    await loadProviderDiagnostics({ silent: true });
    return true;
  } catch (error) {
    workspaceStatusText.textContent = "Workspace unavailable";
    setLogs(`Could not load workspace:\n${error}`);
    setStatus("error");
    return false;
  }
}

async function loadProviderDiagnostics(options = {}) {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  if (!options.silent) {
    setBusy(true);
    setStatus("running");
  }

  try {
    const diagnostics = await requestJson(
      `/api/topics/${editorPath([topic])}/diagnostics`
    );
    diagnosticsPreview.textContent = JSON.stringify(diagnostics, null, 2);
    if (!options.silent) {
      setCommandSummary("GET provider diagnostics", 0, null);
      setLogs("Provider diagnostics loaded.");
      setStatus("success");
    }
  } catch (error) {
    diagnosticsPreview.textContent = "Provider diagnostics unavailable.";
    if (!options.silent) {
      setLogs(String(error));
      setStatus("error");
    }
  } finally {
    if (!options.silent) {
      setBusy(false);
    }
  }
}

async function loadQualityReports(options = {}) {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  if (!options.silent) {
    setBusy(true);
    setStatus("running");
  }

  try {
    const report = await requestJson(`/api/topics/${editorPath([topic])}/quality`);
    renderQualityReport(report);
    if (!options.silent) {
      setCommandSummary("GET quality reports", 0, null);
      setLogs("Quality reports loaded.");
      setStatus("success");
    }
  } catch (error) {
    qualityTargetText.textContent = "unavailable";
    qualityValidationText.textContent = "error";
    qualityFactCheckText.textContent = "error";
    qualityPreview.textContent = "Quality reports unavailable.";
    if (!options.silent) {
      setLogs(String(error));
      setStatus("error");
    }
  } finally {
    if (!options.silent) {
      setBusy(false);
    }
  }
}

function renderQualityReport(report) {
  const target = report.target || {};
  qualityTargetText.textContent = formatQualityTarget(target);
  qualityValidationText.textContent = formatQualityReportStatus(report.validation);
  qualityFactCheckText.textContent = formatQualityReportStatus(report.fact_check);
  qualityPreview.textContent = JSON.stringify(report, null, 2);
}

function formatQualityTarget(target) {
  if (target.target_kind === "missing") {
    return "missing";
  }
  const hash = target.target_content_sha256
    ? target.target_content_sha256.slice(0, 12)
    : "no hash";
  return `${target.target_kind}:${target.target_id} ${hash}`;
}

function formatQualityReportStatus(report) {
  if (!report || !report.exists) {
    return "missing";
  }
  const status = report.report?.status || (report.report?.valid === true ? "passed" : "unknown");
  return report.binding?.is_current_for_target ? status : `${status} stale`;
}

async function exportFinalScript() {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson(`/api/topics/${editorPath([topic])}/export`, {
      method: "POST",
      body: JSON.stringify({
        format: exportFormatSelect.value,
        target: "approved"
      })
    });
    setCommandSummary("POST export final script", 0, null);
    setLogs(`Exported final script (${result.format}):\n${result.path}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function exportVideoPackage() {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }
  setBusy(true);
  setStatus("running");
  try {
    const result = await requestJson(`/api/topics/${editorPath([topic])}/export`, {
      method: "POST",
      body: JSON.stringify({type: "video_package"})
    });
    setCommandSummary("POST export video package", 0, null);
    setLogs(
      `Video package: ${result.path}\n` +
      `Readiness: ${result.publish_readiness}\n` +
      `Missing assets: ${(result.missing_assets || []).join(", ") || "none"}`
    );
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function runQualityAction(action) {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  const endpoint = action === "fact_check" ? "fact-check" : "validate";
  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson(
      `/api/topics/${editorPath([topic])}/${endpoint}`,
      {
        method: "POST",
        body: JSON.stringify({ target: "approved" })
      }
    );
    renderQualityReport(result.report);
    setCommandSummary(`POST ${endpoint}`, 0, null);
    setLogs(`${action === "fact_check" ? "Fact-check" : "Validation"} complete for ${result.target_kind}: ${result.target_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

function renderWorkspace() {
  if (!workspace) {
    clearWorkspace();
    return;
  }

  workspaceStatusText.textContent = `${workspace.topic} [${workspace.status}]`;
  workspaceSummary.innerHTML = "";

  const artifacts = Array.isArray(workspace.artifacts) ? workspace.artifacts : [];
  const prompts = Array.isArray(workspace.prompts) ? workspace.prompts : [];
  const approvedCount = artifacts.filter((item) => item.approval).length;
  const draftCount = artifacts.filter((item) => item.current_draft).length;

  for (const item of [
    ["Artifacts", String(artifacts.length)],
    ["Drafts", String(draftCount)],
    ["Approved", String(approvedCount)],
    ["Prompts", String(prompts.filter((prompt) => prompt.current_revision_id).length)]
  ]) {
    const block = document.createElement("div");
    block.className = "summary-item";
    block.innerHTML = `<span>${item[0]}</span><strong>${item[1]}</strong>`;
    workspaceSummary.appendChild(block);
  }
}

async function loadPromptEditor() {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  const stage = promptStageSelect.value;
  setBusy(true);
  setStatus("running");

  try {
    const [template, history] = await Promise.all([
      requestJson(`/api/topics/${editorPath([topic])}/prompts/${editorPath([stage])}`),
      requestJson(`/api/topics/${editorPath([topic])}/prompts/${editorPath([stage])}/history`)
    ]);
    currentPrompt = template;
    promptSystemTemplate.value = template.system_template || "";
    promptUserTemplate.value = template.user_template || "";
    renderPromptHistory(history.revisions || [], template.revision_id);
    promptPreview.textContent = "Prompt loaded.";
    setCommandSummary(`GET prompt ${stage}`, 0, null);
    setLogs(`Loaded prompt ${stage}: ${template.revision_id}`);
    setStatus("success");
  } catch (error) {
    currentPrompt = null;
    promptSystemTemplate.value = "";
    promptUserTemplate.value = "";
    promptRevisionSelect.innerHTML = "";
    promptPreview.textContent = "No prompt revision loaded.";
    setCommandSummary(`GET prompt ${stage}`, "n/a", null);
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

function renderPromptHistory(revisions, selectedRevisionId) {
  promptRevisionSelect.innerHTML = "";
  for (const revision of revisions) {
    const option = document.createElement("option");
    option.value = revision.revision_id;
    option.textContent = `${revision.revision_id} | ${revision.created_at}`;
    promptRevisionSelect.appendChild(option);
  }
  if (selectedRevisionId) {
    promptRevisionSelect.value = selectedRevisionId;
  }
}

async function savePromptTemplate() {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  const stage = promptStageSelect.value;
  setBusy(true);
  setStatus("running");

  try {
    const revision = await requestJson(
      `/api/topics/${editorPath([topic])}/prompts/${editorPath([stage])}`,
      {
        method: "PUT",
        body: JSON.stringify({
          system_template: promptSystemTemplate.value,
          user_template: promptUserTemplate.value,
          variables_schema: currentPrompt?.variables_schema || {}
        })
      }
    );
    currentPrompt = revision;
    await loadPromptEditor();
    await loadWorkspace();
    setLogs(`Saved prompt ${stage}: ${revision.revision_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function renderPromptTemplate() {
  const topic = activeTopicOrError();
  if (!topic) {
    return;
  }

  const stage = promptStageSelect.value;
  let variables;
  try {
    variables = JSON.parse(promptVariablesInput.value || "{}");
  } catch (error) {
    setLogs(`Invalid variables JSON:\n${error}`);
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    const rendered = await requestJson(
      `/api/topics/${editorPath([topic])}/prompts/${editorPath([stage])}/render`,
      {
        method: "POST",
        body: JSON.stringify({ variables })
      }
    );
    promptPreview.textContent = rendered.combined_text || "";
    setCommandSummary(`POST prompt render ${stage}`, 0, null);
    setLogs(`Rendered prompt ${stage}: ${rendered.render_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function restorePromptTemplate() {
  const topic = activeTopicOrError();
  const revisionId = promptRevisionSelect.value;
  if (!topic || !revisionId) {
    return;
  }

  const stage = promptStageSelect.value;
  setBusy(true);
  setStatus("running");

  try {
    await requestJson(
      `/api/topics/${editorPath([topic])}/prompts/${editorPath([stage])}/restore`,
      {
        method: "POST",
        body: JSON.stringify({ revision_id: revisionId })
      }
    );
    await loadPromptEditor();
    await loadWorkspace();
    setLogs(`Restored prompt ${stage}: ${revisionId}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

function artifactRoute(action) {
  const topic = activeTopicOrError();
  if (!topic) {
    return null;
  }

  const kind = artifactKindSelect.value;
  const itemId = artifactItemIdInput.value.trim();
  const query = itemId ? `?item_id=${encodeURIComponent(itemId)}` : "";
  return `/api/topics/${editorPath([topic])}/artifacts/${editorPath([kind])}/${action}${query}`;
}

async function loadArtifactEditor() {
  const revisionsRoute = artifactRoute("revisions");
  const draftRoute = artifactRoute("draft");
  if (!revisionsRoute || !draftRoute) {
    return;
  }

  setBusy(true);
  setStatus("running");
  currentArtifactRevision = null;
  currentArtifactDraft = null;

  try {
    const data = await requestJson(revisionsRoute);
    renderArtifactRevisions(data.revisions || []);
    await loadSelectedArtifactRevision();

    try {
      currentArtifactDraft = await requestJson(draftRoute);
      artifactDraftText.value = formatArtifactContent(currentArtifactDraft.content);
      setSceneOrderInputFromContent(currentArtifactDraft.content);
      artifactBaseRevisionText.textContent = currentArtifactDraft.base_revision_id;
      artifactBaseShaText.textContent = currentArtifactDraft.base_sha256;
      artifactEditorStatusText.textContent = currentArtifactDraft.is_stale ? "stale draft" : "draft";
    } catch {
      artifactEditorStatusText.textContent = currentArtifactRevision ? "revision" : "empty";
    }

    setCommandSummary("GET artifact editor", 0, null);
    setLogs("Artifact editor loaded.");
    setStatus("success");
  } catch (error) {
    artifactRevisionSelect.innerHTML = "";
    artifactDraftText.value = "";
    artifactEditorStatusText.textContent = "error";
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

function renderArtifactRevisions(revisions) {
  const previousCompareRevision = artifactCompareRevisionSelect.value;
  artifactRevisionSelect.innerHTML = "";
  artifactCompareRevisionSelect.innerHTML = "";
  for (const revision of revisions) {
    const option = document.createElement("option");
    option.value = revision.revision_id;
    option.textContent = `${revision.revision_id} | ${revision.source} | ${revision.created_at}`;
    option.dataset.sha = revision.content_sha256;
    option.dataset.content = JSON.stringify(revision.content);
    artifactRevisionSelect.appendChild(option);
    artifactCompareRevisionSelect.appendChild(option.cloneNode(true));
  }
  if (artifactRevisionSelect.options.length) {
    artifactRevisionSelect.selectedIndex = artifactRevisionSelect.options.length - 1;
    artifactCompareRevisionSelect.selectedIndex = Math.max(
      0,
      artifactCompareRevisionSelect.options.length - 2
    );
    const compareValues = Array.from(artifactCompareRevisionSelect.options).map(
      (option) => option.value
    );
    if (compareValues.includes(previousCompareRevision)) {
      artifactCompareRevisionSelect.value = previousCompareRevision;
    }
  }
}

async function loadSelectedArtifactRevision() {
  const option = artifactRevisionSelect.selectedOptions[0];
  if (!option) {
    currentArtifactRevision = null;
    artifactBaseRevisionText.textContent = "none";
    artifactBaseShaText.textContent = "none";
    return;
  }

  currentArtifactRevision = {
    revision_id: option.value,
    content_sha256: option.dataset.sha,
    content: JSON.parse(option.dataset.content || "null")
  };
  artifactBaseRevisionText.textContent = currentArtifactRevision.revision_id;
  artifactBaseShaText.textContent = currentArtifactRevision.content_sha256;
  artifactDraftText.value = formatArtifactContent(currentArtifactRevision.content);
  setSceneOrderInputFromContent(currentArtifactRevision.content);
}

function formatArtifactContent(content) {
  if (typeof content === "string") {
    return content;
  }
  return JSON.stringify(content ?? {}, null, 2);
}

function parseArtifactDraftContent() {
  if (artifactKindSelect.value === "final_script") {
    return artifactDraftText.value;
  }
  return JSON.parse(artifactDraftText.value || "{}");
}

function sceneIdsFromContent(content) {
  if (!content || !Array.isArray(content.scenes)) {
    return [];
  }
  return content.scenes
    .map((scene) => String(scene.id || "").trim())
    .filter(Boolean);
}

function setSceneOrderInputFromContent(content) {
  sceneOrderInput.value = artifactKindSelect.value === "scenes"
    ? sceneIdsFromContent(content).join(", ")
    : "";
}

function parseSceneOrderInput() {
  return sceneOrderInput.value
    .split(/[,\s]+/)
    .map((value) => value.trim())
    .filter(Boolean);
}

async function saveArtifactDraft() {
  const route = artifactRoute("draft");
  if (!route || !currentArtifactRevision) {
    setLogs("Load an artifact revision first.");
    setStatus("error");
    return;
  }

  let content;
  try {
    content = parseArtifactDraftContent();
  } catch (error) {
    setLogs(`Invalid artifact draft JSON:\n${error}`);
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    currentArtifactDraft = await requestJson(route, {
      method: "PUT",
      body: JSON.stringify({
        base_revision_id: currentArtifactRevision.revision_id,
        base_sha256: currentArtifactRevision.content_sha256,
        content
      })
    });
    artifactEditorStatusText.textContent = "draft";
    await loadWorkspace();
    await loadQualityReports({ silent: true });
    setLogs("Draft saved.");
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function approveArtifact(targetKind) {
  const route = artifactRoute("approve");
  if (!route) {
    return;
  }

  const targetId = targetKind === "revision" ? artifactRevisionSelect.value : "draft_current";
  if (!targetId) {
    setLogs("No target selected.");
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    const approval = await requestJson(route, {
      method: "POST",
      body: JSON.stringify({ target_kind: targetKind, target_id: targetId })
    });
    await loadWorkspace();
    await loadQualityReports({ silent: true });
    setLogs(`Approved ${approval.approved_target_kind}: ${approval.approved_target_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function restoreArtifactRevision() {
  const route = artifactRoute("restore");
  const revisionId = artifactRevisionSelect.value;
  if (!route || !revisionId) {
    setLogs("No revision selected.");
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson(route, {
      method: "POST",
      body: JSON.stringify({ revision_id: revisionId })
    });
    await loadArtifactEditor();
    await loadWorkspace();
    await loadQualityReports({ silent: true });
    setLogs(`Restored artifact revision: ${result.revision.revision_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function reorderScenes() {
  const route = artifactRoute("reorder");
  if (!route || artifactKindSelect.value !== "scenes" || !currentArtifactRevision) {
    setLogs("Load a scenes revision first.");
    setStatus("error");
    return;
  }

  const sceneIds = parseSceneOrderInput();
  if (!sceneIds.length) {
    setLogs("Scene order is required.");
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    currentArtifactDraft = await requestJson(route, {
      method: "POST",
      body: JSON.stringify({
        base_revision_id: currentArtifactRevision.revision_id,
        base_sha256: currentArtifactRevision.content_sha256,
        scene_ids: sceneIds
      })
    });
    artifactDraftText.value = formatArtifactContent(currentArtifactDraft.content);
    setSceneOrderInputFromContent(currentArtifactDraft.content);
    artifactEditorStatusText.textContent = "draft";
    await loadWorkspace();
    setCommandSummary("POST reorder scenes", 0, null);
    setLogs("Scenes reordered and saved as draft.");
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function compareArtifactRevisions() {
  const route = artifactRoute("compare");
  const leftRevisionId = artifactCompareRevisionSelect.value;
  const rightRevisionId = artifactRevisionSelect.value;
  if (!route || !leftRevisionId || !rightRevisionId) {
    setLogs("Select two revisions first.");
    setStatus("error");
    return;
  }

  const separator = route.includes("?") ? "&" : "?";
  const compareRoute = [
    route,
    separator,
    `left=${encodeURIComponent(leftRevisionId)}`,
    `&right=${encodeURIComponent(rightRevisionId)}`
  ].join("");

  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson(compareRoute);
    artifactComparePreview.textContent = result.changed
      ? result.diff
      : "No content changes.";
    setCommandSummary("GET artifact compare", 0, null);
    setLogs(`Compared ${result.left.revision_id} -> ${result.right.revision_id}`);
    setStatus("success");
  } catch (error) {
    artifactComparePreview.textContent = "Diff unavailable.";
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
}

async function regenerateSelectedArtifact() {
  const topic = activeTopicOrError();
  const kind = artifactKindSelect.value;
  const sceneId = artifactItemIdInput.value.trim();
  if (!topic || !sceneId) {
    setLogs("Scene id is required.");
    setStatus("error");
    return;
  }
  if (kind !== "scenes" && kind !== "scene_script") {
    setLogs("Regenerate is available for scenes and scene_script.");
    setStatus("error");
    return;
  }

  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson(`/api/topics/${editorPath([topic])}/regenerate`, {
      method: "POST",
      body: JSON.stringify({
        artifact_ref: { kind: artifactKindSelect.value, item_id: sceneId },
        mock: true
      })
    });
    await loadArtifactEditor();
    await loadWorkspace();
    await loadQualityReports({ silent: true });
    const label = kind === "scenes" ? "scene" : "scene script";
    setLogs(`Regenerated ${label}: ${result.revision.revision_id}`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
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
  setCommandSummary("starting job...", "n/a", null);
  setLogs("Starting job...");

  try {
    const job = await requestJson("/api/jobs", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    currentJobId = job.job_id;
    updateControls();
    setCommandSummary(job.command, "n/a", null);
    setLogs(formatCommandOutput(job));

    const result = await pollJob(job.job_id);
    const success = result.status === "succeeded";
    currentJobId = null;
    updateControls();

    setCommandSummary(result.command, result.returncode, result.duration_sec);
    setLogs(formatCommandOutput(result));
    setStatus(success ? "success" : "error");

    if (success && options.refreshTopics) {
      await loadTopics();
    }

    return { ...result, success };
  } catch (error) {
    currentJobId = null;
    updateControls();
    setCommandSummary("request failed", "n/a", null);
    setLogs(String(error));
    setStatus("error");
    return { success: false, error: String(error) };
  } finally {
    setBusy(false);
  }
}

async function pollJob(jobId) {
  let latest = await requestJson(`/api/jobs/${editorPath([jobId])}`);
  while (["queued", "running", "cancel_requested"].includes(latest.status)) {
    setCommandSummary(latest.command, latest.returncode, latest.duration_sec);
    setLogs(formatCommandOutput(latest));
    await delay(1000);
    latest = await requestJson(`/api/jobs/${editorPath([jobId])}`);
  }
  return latest;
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

  setBusy(true);
  setStatus("running");

  try {
    const result = await requestJson("/api/topics", {
      method: "POST",
      body: JSON.stringify({ topic: newTopic, overwrite })
    });
    await loadTopics();
    const topicId = result.topic.id;
    setActiveTopic(topicId);
    newTopicInput.value = "";
    setCommandSummary("POST create topic", 0, null);
    setLogs(`Created topic "${topicId}".`);
    setStatus("success");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  } finally {
    setBusy(false);
  }
});

for (const button of topicActionButtons) {
  button.addEventListener("click", async () => {
    const action = button.dataset.topicAction;

    if (action === "list") {
      const loaded = await loadTopics();
      if (loaded) {
        setCommandSummary("GET topics", 0, null);
        setLogs("Topics refreshed.");
        setStatus("success");
      }
      return;
    }

    const topic = activeTopicOrError();
    if (!topic) {
      return;
    }

    if (action === "delete" && !window.confirm(`Delete topic '${topic}'?`)) {
      return;
    }

    if (action === "archive") {
      if (!window.confirm(`Archive topic '${topic}'?`)) {
        return;
      }
      setBusy(true);
      setStatus("running");
      try {
        const result = await requestJson(
          `/api/topics/${editorPath([topic])}/archive`,
          {
            method: "POST",
            body: JSON.stringify({})
          }
        );
        await loadTopics();
        await loadWorkspace();
        setCommandSummary("POST archive topic", 0, null);
        setLogs(`Archived topic "${result.topic.id}".`);
        setStatus("success");
      } catch (error) {
        setLogs(String(error));
        setStatus("error");
      } finally {
        setBusy(false);
      }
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

async function cancelCurrentJob() {
  if (!currentJobId) {
    return;
  }

  try {
    const job = await requestJson(`/api/jobs/${editorPath([currentJobId])}/cancel`, {
      method: "POST",
      body: JSON.stringify({})
    });
    setLogs(formatCommandOutput(job));
    setStatus("running");
  } catch (error) {
    setLogs(String(error));
    setStatus("error");
  }
}

refreshWorkspaceButton.addEventListener("click", async () => {
  await loadWorkspace();
});

loadPromptButton.addEventListener("click", loadPromptEditor);
savePromptButton.addEventListener("click", savePromptTemplate);
renderPromptButton.addEventListener("click", renderPromptTemplate);
restorePromptButton.addEventListener("click", restorePromptTemplate);
refreshQualityButton.addEventListener("click", loadQualityReports);
exportFinalScriptButton.addEventListener("click", exportFinalScript);
exportVideoPackageButton.addEventListener("click", exportVideoPackage);
validateFinalScriptButton.addEventListener("click", () => runQualityAction("validate"));
factCheckFinalScriptButton.addEventListener("click", () => runQualityAction("fact_check"));
refreshDiagnosticsButton.addEventListener("click", loadProviderDiagnostics);

promptStageSelect.addEventListener("change", () => {
  currentPrompt = null;
  promptRevisionSelect.innerHTML = "";
  promptSystemTemplate.value = "";
  promptUserTemplate.value = "";
  promptPreview.textContent = "Rendered prompt will appear here.";
});

loadArtifactButton.addEventListener("click", loadArtifactEditor);
saveArtifactDraftButton.addEventListener("click", saveArtifactDraft);
approveArtifactDraftButton.addEventListener("click", () => approveArtifact("draft"));
approveArtifactRevisionButton.addEventListener("click", () => approveArtifact("revision"));
compareArtifactRevisionButton.addEventListener("click", compareArtifactRevisions);
restoreArtifactRevisionButton.addEventListener("click", restoreArtifactRevision);
reorderScenesButton.addEventListener("click", reorderScenes);
regenerateSceneScriptButton.addEventListener("click", regenerateSelectedArtifact);

artifactRevisionSelect.addEventListener("change", () => {
  loadSelectedArtifactRevision();
  currentArtifactDraft = null;
  artifactEditorStatusText.textContent = currentArtifactRevision ? "revision" : "empty";
  artifactComparePreview.textContent = "Diff will appear here.";
});

artifactCompareRevisionSelect.addEventListener("change", () => {
  artifactComparePreview.textContent = "Diff will appear here.";
});

artifactKindSelect.addEventListener("change", () => {
  currentArtifactRevision = null;
  currentArtifactDraft = null;
  artifactRevisionSelect.innerHTML = "";
  artifactCompareRevisionSelect.innerHTML = "";
  artifactDraftText.value = "";
  sceneOrderInput.value = "";
  artifactBaseRevisionText.textContent = "none";
  artifactBaseShaText.textContent = "none";
  artifactEditorStatusText.textContent = "idle";
  artifactComparePreview.textContent = "Diff will appear here.";
});

clearLogsButton.addEventListener("click", () => {
  setCommandSummary("none", "n/a", null);
  setLogs("");
  setStatus("not started");
});

cancelJobButton.addEventListener("click", cancelCurrentJob);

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
