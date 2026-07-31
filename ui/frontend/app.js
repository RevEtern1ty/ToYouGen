import { ApiError, request, topicPath, uploadAsset } from "./api.js";
import {
  artifactStatus,
  guardUnsaved,
  rememberWorkspace,
  restoreWorkspaceChoice,
  setDirty,
  state,
} from "./state.js";
import {
  renderContext,
  renderExport,
  renderFailure,
  renderFinal,
  renderHistory,
  renderJobs,
  renderLoading,
  renderNavigation,
  renderOutline,
  renderProjectRail,
  renderProjects,
  renderPrompts,
  renderQuality,
  renderScenes,
  renderScripts,
  renderSettings,
} from "./views.js";

const elements = {
  projectList: document.querySelector("#project-list"),
  workspaceNav: document.querySelector("#workspace-nav"),
  main: document.querySelector("#main-view"),
  crumb: document.querySelector("#project-crumb"),
  connection: document.querySelector("#connection-state"),
  jobCount: document.querySelector("#job-count"),
  toastRegion: document.querySelector("#toast-region"),
  projectDialog: document.querySelector("#project-dialog"),
  projectForm: document.querySelector("#project-form"),
  assemblyDialog: document.querySelector("#assembly-dialog"),
};

const cache = {
  context: null,
  prompt: null,
  promptPreview: null,
  outlineRevisions: [],
  scriptRevisions: [],
  finalRevisions: [],
  history: null,
  jobLog: null,
  export: null,
  settings: null,
  finalSearch: "",
};
let polling = false;

window.addEventListener("beforeunload", (event) => {
  if (!state.dirty) return;
  event.preventDefault();
  event.returnValue = "";
});

document.addEventListener("input", (event) => {
  if (event.target.matches("[data-dirty='true']")) setDirty(true);
  if (event.target.id === "script-narration") updateLiveCounts(event.target.value);
  if (event.target.id === "final-editor") updateLiveCounts(event.target.value);
});

document.addEventListener("change", (event) => {
  if (event.target.id === "history-target") {
    void runAction(() => loadHistory(event.target.value));
  }
  if (event.target.id === "asset-kind") syncAssetSceneControl();
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  event.preventDefault();
  void runAction(() => handleAction(button.dataset.action, button));
});

elements.projectForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void runAction(createProject);
});

void initialize();

async function initialize() {
  await loadProjects();
  const remembered = restoreWorkspaceChoice();
  const rememberedProject = state.projects.find(
    (project) => project.topic_id === remembered.topicId,
  );
  if (remembered.topicId && rememberedProject && !rememberedProject.error) {
    await openProject(remembered.topicId, remembered.view);
  } else {
    state.topicId = null;
    state.workspace = null;
    state.view = "projects";
    rememberWorkspace();
    renderChrome();
    elements.main.innerHTML = renderProjects(state.projects);
  }
  window.setInterval(() => void pollJobs(), 1000);
}

async function loadProjects() {
  const payload = await request("/api/projects");
  state.projects = payload.projects;
  setConnection(true);
  renderChrome();
}

async function openProject(topicId, preferredView = "context") {
  if (!guardUnsaved()) return;
  setDirty(false);
  elements.main.innerHTML = renderLoading();
  const [workspace, jobs] = await Promise.all([
    request(topicPath(topicId, "/workspace")),
    request(`/api/jobs?topic_id=${encodeURIComponent(topicId)}`),
  ]);
  state.topicId = topicId;
  state.workspace = workspace;
  state.jobs = jobs.jobs;
  state.view = preferredView === "projects" ? "context" : preferredView;
  state.sceneId = workspace.scenes.scenes[0]?.scene_id || null;
  state.scriptSceneId = state.sceneId;
  state.lastTerminalJobIds = new Set(
    state.jobs.filter(isTerminalJob).map((job) => job.job_id),
  );
  clearCache();
  rememberWorkspace();
  renderChrome();
  await renderCurrentView();
}

function clearCache() {
  for (const key of Object.keys(cache)) {
    cache[key] = key.endsWith("Revisions") ? [] : null;
  }
  cache.finalSearch = "";
}

function renderChrome() {
  const projectMode = state.view === "projects" || !state.topicId;
  document.querySelector(".workspace-shell").classList.toggle(
    "project-mode",
    projectMode,
  );
  elements.projectList.innerHTML = renderProjectRail(state.projects, state.topicId);
  elements.workspaceNav.innerHTML = renderNavigation(
    state.view,
    state.workspace,
    state.jobs,
  );
  const project = state.projects.find((item) => item.topic_id === state.topicId);
  elements.crumb.textContent = project && !projectMode
    ? `${project.title} / ${state.view.replaceAll("_", " ")}`
    : "Projects";
  const activeJobs = state.jobs.filter(
    (job) => !isTerminalJob(job),
  ).length;
  elements.jobCount.textContent = String(activeJobs);
}

async function renderCurrentView() {
  renderChrome();
  if (state.view === "projects" || !state.topicId || !state.workspace) {
    elements.main.innerHTML = renderProjects(state.projects);
    return;
  }
  elements.main.innerHTML = renderLoading();
  try {
    if (state.view === "context") {
      cache.context = await request(topicPath(state.topicId, "/context"));
      elements.main.innerHTML = renderContext(cache.context);
    } else if (state.view === "prompts") {
      await loadPrompt();
    } else if (state.view === "outline") {
      const [outline, revisions] = await Promise.all([
        request(topicPath(state.topicId, "/outline")),
        request(topicPath(state.topicId, "/outline/revisions")),
      ]);
      state.workspace.outline = outline;
      cache.outlineRevisions = revisions.revisions;
      elements.main.innerHTML = renderOutline(
        outline,
        state.outlineMode,
        cache.outlineRevisions,
      );
    } else if (state.view === "scenes") {
      await refreshScenes();
    } else if (state.view === "scripts") {
      await refreshScripts();
    } else if (state.view === "final") {
      await refreshFinal();
    } else if (state.view === "quality") {
      elements.main.innerHTML = renderQuality(state.workspace);
    } else if (state.view === "history") {
      if (!cache.history) {
        const first = state.workspace.artifact_summaries[0];
        await loadHistory(`${first.artifact_kind}|${first.artifact_id}`, false);
      }
      elements.main.innerHTML = renderHistory(state.workspace, cache.history);
    } else if (state.view === "jobs") {
      elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
    } else if (state.view === "export") {
      await refreshExport();
    } else if (state.view === "settings") {
      cache.settings = await request(topicPath(state.topicId, "/provider-settings"));
      elements.main.innerHTML = renderSettings(cache.settings);
    }
    elements.main.focus({ preventScroll: true });
  } catch (error) {
    elements.main.innerHTML = renderFailure(errorMessage(error));
    throw error;
  }
}

async function handleAction(action, button) {
  const actions = {
    "show-projects": showProjects,
    "create-project": () => elements.projectDialog.showModal(),
    "close-project-dialog": () => elements.projectDialog.close(),
    "open-project": () => openProject(button.dataset.topicId),
    "delete-project": () => deleteProject(button.dataset.topicId),
    navigate: () => navigate(button.dataset.view),
    refresh: refreshAll,
    "open-jobs": () => navigate("jobs"),
    "save-context": saveContext,
    "select-prompt-stage": () => selectPromptStage(button.dataset.stage),
    "save-prompt": savePrompt,
    "preview-prompt": previewPrompt,
    "load-prompt-history": loadPromptHistory,
    "compare-prompt": () => comparePrompt(button.dataset.revisionId),
    "restore-prompt": () => restorePrompt(button.dataset.revisionId),
    "reset-prompt": resetPrompt,
    "generate-outline": () => submitGeneration("/regenerate/outline", "Outline generation queued."),
    "save-outline": saveOutline,
    "approve-outline": approveOutline,
    "outline-mode": () => changeOutlineMode(button.dataset.mode),
    "add-outline-section": addOutlineSection,
    "remove-outline-section": () => removeOutlineSection(Number(button.dataset.index)),
    "generate-scenes": () => submitGeneration("/generate/scenes", "Scene generation queued."),
    "select-scene": () => selectScene(button.dataset.sceneId),
    "add-scene": addScene,
    "save-scene": saveScene,
    "approve-scene": approveScene,
    "approve-all-scenes": approveAllScenes,
    "delete-scene": deleteScene,
    "move-scene-up": () => moveScene(-1),
    "move-scene-down": () => moveScene(1),
    "regenerate-scene": regenerateScene,
    "select-script-scene": () => selectScriptScene(button.dataset.sceneId),
    "generate-missing-scripts": generateMissingScripts,
    "regenerate-script": regenerateScript,
    "save-script": saveScript,
    "approve-script": approveScript,
    "load-script-history": loadScriptHistory,
    "assemble-final": assembleFinal,
    "save-final": saveFinal,
    "approve-final": approveFinal,
    "search-final": searchFinal,
    "validate-final": () => submitQuality("validate"),
    "fact-check-final": () => submitQuality("fact-check"),
    "load-inline-history": () => loadInlineHistory(button.dataset.kind, button.dataset.artifactId),
    "view-inline-revision": () => viewInlineRevision(
      button.dataset.kind,
      button.dataset.artifactId,
      button.dataset.revisionId,
    ),
    "restore-inline-revision": () => restoreArtifact(
      button.dataset.kind,
      button.dataset.artifactId,
      button.dataset.revisionId,
      button.dataset.currentSha,
    ),
    "load-history": () => loadHistory(document.querySelector("#history-target")?.value),
    "compare-history": compareHistory,
    "restore-history": restoreHistory,
    "show-history-revision": showHistoryRevision,
    "select-history-revision": () => selectHistoryRevision(button.dataset.revisionId),
    "refresh-jobs": refreshJobsView,
    "show-job-log": () => showJobLog(button.dataset.jobId),
    "cancel-job": () => cancelJob(button.dataset.jobId),
    "upload-asset": importAsset,
    "delete-asset": () => deleteAsset(button.dataset.assetId),
    "save-youtube-metadata": saveYoutubeMetadata,
    "save-music-metadata": saveMusicMetadata,
    "create-export": createExport,
    "show-export": () => showExport(button.dataset.exportId),
    "close-assembly-dialog": () => elements.assemblyDialog.close(),
    "assembly-keep": keepAssemblyDraft,
    "assembly-use-generated": useGeneratedAssembly,
    "assembly-replace": replaceWithGeneratedAssembly,
  };
  const handler = actions[action];
  if (handler) await handler();
}

function showProjects() {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.view = "projects";
  rememberWorkspace();
  renderChrome();
  elements.main.innerHTML = renderProjects(state.projects);
}

async function navigate(view) {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.view = view;
  rememberWorkspace();
  await renderCurrentView();
}

async function refreshAll() {
  if (!guardUnsaved()) return;
  setDirty(false);
  await loadProjects();
  if (state.topicId) await refreshWorkspace();
  await renderCurrentView();
  toast("Workspace refreshed.", "success");
}

async function createProject() {
  const form = new FormData(elements.projectForm);
  const project = await request("/api/projects", {
    method: "POST",
    body: {
      topic_id: form.get("topic_id"),
      title: form.get("title"),
      niche: form.get("niche") || null,
      language: form.get("language"),
      style: form.get("style"),
      target_duration_sec: integerValue(
        form.get("target_duration_minutes"),
        "Target duration",
      ) * 60,
      context: form.get("context"),
    },
  });
  elements.projectDialog.close();
  elements.projectForm.reset();
  await loadProjects();
  await openProject(project.topic_id);
  toast("Project created.", "success");
}

async function deleteProject(topicId) {
  const confirmation = window.prompt(`Type ${topicId} to delete this project.`);
  if (confirmation === null) return;
  await request(`/api/projects/${encodeURIComponent(topicId)}`, {
    method: "DELETE",
    body: { confirmation },
  });
  if (state.topicId === topicId) {
    state.topicId = null;
    state.workspace = null;
    state.jobs = [];
    state.view = "projects";
    setDirty(false);
  }
  await loadProjects();
  renderChrome();
  elements.main.innerHTML = renderProjects(state.projects);
  toast("Project deleted.", "success");
}

async function saveContext() {
  const content = document.querySelector("#context-editor").value;
  cache.context = await request(topicPath(state.topicId, "/context"), {
    method: "PUT",
    body: {
      content,
      expected_content_sha256: cache.context.content_sha256,
    },
  });
  setDirty(false);
  elements.main.innerHTML = renderContext(cache.context);
  await refreshWorkspace(false);
  toast("Context saved.", "success");
}

async function loadPrompt() {
  const [prompt, revisions] = await Promise.all([
    request(topicPath(state.topicId, `/prompts/${state.promptStage}`)),
    request(topicPath(state.topicId, `/prompts/${state.promptStage}/revisions`)),
  ]);
  prompt.revisions = revisions.revisions;
  cache.prompt = prompt;
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview);
}

async function selectPromptStage(stage) {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.promptStage = stage;
  cache.promptPreview = null;
  await loadPrompt();
}

function promptEditorPayload(includeVariables = false) {
  const schema = parseJsonInput("#prompt-schema", "Variable schema");
  const payload = {
    name: document.querySelector("#prompt-name").value,
    description: document.querySelector("#prompt-description").value,
    system_template: document.querySelector("#prompt-system").value,
    user_template: document.querySelector("#prompt-user").value,
    variable_schema: schema,
  };
  if (includeVariables) payload.variables = readPromptVariables(schema);
  return payload;
}

async function savePrompt() {
  const payload = promptEditorPayload();
  payload.expected_content_sha256 = cache.prompt.active.content_sha256;
  cache.prompt = await request(
    topicPath(state.topicId, `/prompts/${state.promptStage}`),
    { method: "PUT", body: payload },
  );
  setDirty(false);
  await loadPrompt();
  await refreshWorkspace(false);
  toast("Prompt revision saved.", "success");
}

async function previewPrompt() {
  cache.promptPreview = await request(
    topicPath(state.topicId, `/prompts/${state.promptStage}/preview`),
    { method: "POST", body: promptEditorPayload(true) },
  );
  cache.prompt = {
    ...cache.prompt,
    active: {
      ...cache.prompt.active,
      ...promptEditorPayload(),
    },
  };
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview);
}

async function loadPromptHistory() {
  const payload = await request(
    topicPath(state.topicId, `/prompts/${state.promptStage}/revisions`),
  );
  cache.prompt.revisions = payload.revisions;
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview);
}

async function comparePrompt(revisionId) {
  const activeId = cache.prompt.active.prompt_revision_id;
  const query = new URLSearchParams({
    left_revision_id: revisionId,
    right_revision_id: activeId,
  });
  const result = await request(
    topicPath(state.topicId, `/prompts/${state.promptStage}/compare?${query}`),
  );
  cache.prompt.diff = result.diff;
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview);
}

async function restorePrompt(revisionId) {
  if (!window.confirm("Restore this prompt revision as a new active revision?")) return;
  await request(topicPath(state.topicId, `/prompts/${state.promptStage}/restore`), {
    method: "POST",
    body: {
      prompt_revision_id: revisionId,
      expected_content_sha256: cache.prompt.active.content_sha256,
    },
  });
  setDirty(false);
  cache.promptPreview = null;
  await loadPrompt();
  toast("Prompt restored.", "success");
}

async function resetPrompt() {
  if (!window.confirm("Reset this topic prompt to its inherited default?")) return;
  await request(topicPath(state.topicId, `/prompts/${state.promptStage}/reset`), {
    method: "POST",
    body: { expected_content_sha256: cache.prompt.active.content_sha256 },
  });
  setDirty(false);
  cache.promptPreview = null;
  await loadPrompt();
  toast("Prompt reset.", "success");
}

function changeOutlineMode(mode) {
  if (state.workspace.outline.outline) {
    state.workspace.outline.outline = readOutlineEditor();
  }
  state.outlineMode = mode;
  elements.main.innerHTML = renderOutline(
    state.workspace.outline,
    state.outlineMode,
    cache.outlineRevisions,
  );
}

function readOutlineEditor() {
  if (state.outlineMode === "raw") return parseJsonInput("#outline-raw", "Outline");
  const previous = state.workspace.outline.outline || {};
  const sections = [...document.querySelectorAll("[data-section-index]")].map((node) => ({
    id: node.querySelector("[data-field='id']").value,
    title: node.querySelector("[data-field='title']").value,
    purpose: node.querySelector("[data-field='purpose']").value,
    key_points: lines(node.querySelector("[data-field='key_points']").value),
    estimated_duration_sec: integerValue(
      node.querySelector("[data-field='estimated_duration_sec']").value,
      "Section duration",
    ),
  }));
  return {
    ...previous,
    topic: state.topicId,
    title: document.querySelector("#outline-title").value,
    language: document.querySelector("#outline-language").value,
    style: document.querySelector("#outline-style").value,
    target_duration_sec: integerValue(
      document.querySelector("#outline-duration").value,
      "Target duration",
    ),
    sections,
  };
}

function addOutlineSection() {
  const content = readOutlineEditor();
  const number = content.sections.length + 1;
  content.sections.push({
    id: `section_${String(number).padStart(3, "0")}`,
    title: "New section",
    purpose: "Define this section.",
    key_points: ["Add a verified point."],
    estimated_duration_sec: 30,
  });
  state.workspace.outline.outline = content;
  setDirty(true);
  elements.main.innerHTML = renderOutline(
    state.workspace.outline,
    state.outlineMode,
    cache.outlineRevisions,
  );
}

function removeOutlineSection(index) {
  const content = readOutlineEditor();
  if (content.sections.length <= 1) {
    throw new ApiError("The outline must keep at least one section.");
  }
  content.sections.splice(index, 1);
  state.workspace.outline.outline = content;
  setDirty(true);
  elements.main.innerHTML = renderOutline(
    state.workspace.outline,
    state.outlineMode,
    cache.outlineRevisions,
  );
}

async function saveOutline() {
  const content = readOutlineEditor();
  await request(topicPath(state.topicId, "/outline/draft"), {
    method: "PUT",
    body: draftRequest(content, state.workspace.outline.summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await renderCurrentView();
  toast("Outline draft saved.", "success");
}

async function approveOutline() {
  const summary = state.workspace.outline.summary;
  const result = await request(topicPath(state.topicId, "/outline/approve"), {
    method: "POST",
    body: approvalRequest(summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await renderCurrentView();
  toast(`Outline approved: ${result.approved_revision_id}`, "success");
}

async function refreshScenes() {
  const scenes = await request(topicPath(state.topicId, "/scenes"));
  state.workspace.scenes = scenes;
  if (!scenes.scenes.some((scene) => scene.scene_id === state.sceneId)) {
    state.sceneId = scenes.scenes[0]?.scene_id || null;
  }
  elements.main.innerHTML = renderScenes(
    scenes,
    state.sceneId,
    state.workspace.outline,
  );
}

function selectScene(sceneId) {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.sceneId = sceneId;
  elements.main.innerHTML = renderScenes(
    state.workspace.scenes,
    sceneId,
    state.workspace.outline,
  );
}

function readSceneEditor() {
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  return {
    ...(current?.scene || {}),
    id: state.sceneId,
    title: document.querySelector("#scene-title").value,
    section_id: document.querySelector("#scene-section").value,
    narration_goal: document.querySelector("#scene-goal").value,
    visual_summary: document.querySelector("#scene-visual").value,
    mood: document.querySelector("#scene-mood").value,
    duration_sec_estimate: integerValue(
      document.querySelector("#scene-duration").value,
      "Scene duration",
    ),
    image_count: integerValue(
      document.querySelector("#scene-images").value,
      "Image count",
    ),
    status: document.querySelector("#scene-status").value,
    fact_claim_ids: commaList(document.querySelector("#scene-facts").value),
  };
}

async function addScene() {
  const section = state.workspace.outline.outline?.sections?.[0];
  if (!section) throw new ApiError("Approve an outline before adding scenes.");
  const scene = {
    section_id: section.id,
    title: "New scene",
    narration_goal: "Define the narration goal.",
    narration: "",
    duration_sec_estimate: 30,
    visual_summary: "Define the visual direction.",
    mood: "clear",
    image_count: 1,
    fact_claim_ids: [],
    status: "planned",
  };
  const created = await request(topicPath(state.topicId, "/scenes"), {
    method: "POST",
    body: {
      scene,
      expected_scene_plan_content_sha256:
        state.workspace.scenes.scene_plan_content_sha256,
    },
  });
  state.sceneId = created.scene_id;
  await refreshWorkspace(false);
  await refreshScenes();
  toast("Scene added.", "success");
}

async function saveScene() {
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  await request(topicPath(state.topicId, `/scenes/${state.sceneId}/draft`), {
    method: "PUT",
    body: draftRequest(readSceneEditor(), current.summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScenes();
  toast("Scene draft saved.", "success");
}

async function approveScene() {
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  await request(topicPath(state.topicId, `/scenes/${state.sceneId}/approve`), {
    method: "POST",
    body: approvalRequest(current.summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScenes();
  toast("Scene approved.", "success");
}

async function approveAllScenes() {
  await request(topicPath(state.topicId, "/scenes/approve-all"), {
    method: "POST",
    body: {},
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScenes();
  toast("All scenes approved.", "success");
}

async function deleteScene() {
  if (!window.confirm(`Remove ${state.sceneId} from the active scene plan?`)) return;
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  await request(topicPath(state.topicId, `/scenes/${state.sceneId}`), {
    method: "DELETE",
    body: {
      expected_scene_plan_content_sha256:
        state.workspace.scenes.scene_plan_content_sha256,
      expected_scene_content_sha256: current.summary.content_sha256,
      confirm: true,
    },
  });
  state.sceneId = null;
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScenes();
  toast("Scene removed from the active plan.", "success");
}

async function moveScene(offset) {
  if (!guardUnsaved()) return;
  const ids = state.workspace.scenes.scenes.map((scene) => scene.scene_id);
  const index = ids.indexOf(state.sceneId);
  const target = index + offset;
  if (target < 0 || target >= ids.length) return;
  [ids[index], ids[target]] = [ids[target], ids[index]];
  await request(topicPath(state.topicId, "/scenes/reorder"), {
    method: "POST",
    body: {
      scene_ids: ids,
      expected_scene_plan_content_sha256:
        state.workspace.scenes.scene_plan_content_sha256,
    },
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScenes();
}

async function regenerateScene() {
  await submitGeneration(
    `/regenerate/scenes/${encodeURIComponent(state.sceneId)}`,
    `${state.sceneId} regeneration queued.`,
  );
}

async function refreshScripts() {
  const scenes = await request(topicPath(state.topicId, "/scenes"));
  state.workspace.scenes = scenes;
  const scripts = await Promise.all(
    scenes.scenes.map((scene) =>
      request(topicPath(state.topicId, `/scene-scripts/${scene.scene_id}`)),
    ),
  );
  state.workspace.scene_scripts = scripts;
  if (!scenes.scenes.some((scene) => scene.scene_id === state.scriptSceneId)) {
    state.scriptSceneId = scenes.scenes[0]?.scene_id || null;
  }
  elements.main.innerHTML = renderScripts(
    scenes,
    scripts,
    state.scriptSceneId,
    cache.scriptRevisions,
  );
}

async function selectScriptScene(sceneId) {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.scriptSceneId = sceneId;
  cache.scriptRevisions = [];
  await refreshScripts();
}

async function generateMissingScripts() {
  const missing = state.workspace.scene_scripts.filter(
    (script) => !script.summary.available,
  );
  if (!missing.length) {
    toast("All active scene scripts are generated.");
    return;
  }
  const options = await generationOptions();
  for (const script of missing) {
    await request(
      topicPath(
        state.topicId,
        `/regenerate/scene-scripts/${encodeURIComponent(script.scene_id)}`,
      ),
      { method: "POST", body: options },
    );
  }
  await refreshJobs(false);
  toast(`${missing.length} scene-script jobs queued.`, "success");
}

async function regenerateScript() {
  await submitGeneration(
    `/regenerate/scene-scripts/${encodeURIComponent(state.scriptSceneId)}`,
    `${state.scriptSceneId} script generation queued.`,
  );
}

function readScriptEditor() {
  const narration = document.querySelector("#script-narration").value;
  return {
    id: state.scriptSceneId,
    title: document.querySelector("#script-title").value,
    narration,
    word_count: narration.trim() ? narration.trim().split(/\s+/).length : 0,
    estimated_duration_sec: integerValue(
      document.querySelector("#script-duration").value,
      "Estimated duration",
    ),
    status: document.querySelector("#script-status").value,
  };
}

async function saveScript() {
  const current = state.workspace.scene_scripts.find(
    (script) => script.scene_id === state.scriptSceneId,
  );
  await request(
    topicPath(state.topicId, `/scene-scripts/${state.scriptSceneId}/draft`),
    {
      method: "PUT",
      body: draftRequest(readScriptEditor(), current.summary),
    },
  );
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScripts();
  toast("Scene script draft saved.", "success");
}

async function approveScript() {
  const current = state.workspace.scene_scripts.find(
    (script) => script.scene_id === state.scriptSceneId,
  );
  await request(
    topicPath(state.topicId, `/scene-scripts/${state.scriptSceneId}/approve`),
    { method: "POST", body: approvalRequest(current.summary) },
  );
  setDirty(false);
  await refreshWorkspace(false);
  await refreshScripts();
  toast("Scene script approved.", "success");
}

async function loadScriptHistory() {
  const payload = await artifactRevisions("scene_script", state.scriptSceneId);
  cache.scriptRevisions = payload.revisions;
  await refreshScripts();
}

async function refreshFinal() {
  const [finalScript, revisions] = await Promise.all([
    request(topicPath(state.topicId, "/final-script")),
    artifactRevisions("final_script", "final_script"),
  ]);
  state.workspace.final_script = finalScript;
  cache.finalRevisions = revisions.revisions;
  elements.main.innerHTML = renderFinal(
    finalScript,
    cache.finalRevisions,
    cache.finalSearch,
  );
}

async function assembleFinal() {
  const summary = state.workspace.final_script.summary;
  const result = await request(topicPath(state.topicId, "/final-script/assemble"), {
    method: "POST",
    body: {},
  });
  state.pendingAssembly = {
    revisionId: result.revision.revision_id,
    currentSha: summary.content_sha256,
  };
  if (result.draft_preserved) {
    elements.assemblyDialog.showModal();
    return;
  }
  await refreshWorkspace(false);
  await refreshFinal();
  toast("Final script assembled.", "success");
}

function keepAssemblyDraft() {
  elements.assemblyDialog.close();
  state.pendingAssembly = null;
  void runAction(async () => {
    await refreshWorkspace(false);
    await refreshFinal();
    toast("Current draft kept. The generated revision is in History.", "success");
  });
}

async function useGeneratedAssembly() {
  elements.assemblyDialog.close();
  await restorePendingAssembly();
}

async function replaceWithGeneratedAssembly() {
  if (!window.confirm("Replace the current draft with the generated revision?")) return;
  elements.assemblyDialog.close();
  await restorePendingAssembly();
}

async function restorePendingAssembly() {
  const pending = state.pendingAssembly;
  if (!pending) return;
  await restoreArtifact(
    "final_script",
    "final_script",
    pending.revisionId,
    pending.currentSha,
  );
  state.pendingAssembly = null;
  toast("Generated revision is now the active draft.", "success");
}

async function saveFinal() {
  const text = document.querySelector("#final-editor").value;
  await request(topicPath(state.topicId, "/final-script/draft"), {
    method: "PUT",
    body: draftRequest(text, state.workspace.final_script.summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshFinal();
  toast("Final script draft saved.", "success");
}

async function approveFinal() {
  await request(topicPath(state.topicId, "/final-script/approve"), {
    method: "POST",
    body: approvalRequest(state.workspace.final_script.summary),
  });
  setDirty(false);
  await refreshWorkspace(false);
  await refreshFinal();
  toast("Final script approved.", "success");
}

function searchFinal() {
  const editor = document.querySelector("#final-editor");
  const search = document.querySelector("#final-search").value;
  cache.finalSearch = search;
  if (!editor || !search) return;
  const start = editor.selectionEnd || 0;
  let index = editor.value.toLocaleLowerCase().indexOf(
    search.toLocaleLowerCase(),
    start,
  );
  if (index < 0) {
    index = editor.value.toLocaleLowerCase().indexOf(search.toLocaleLowerCase());
  }
  if (index < 0) {
    toast("No match found.");
    return;
  }
  editor.focus();
  editor.setSelectionRange(index, index + search.length);
}

async function submitQuality(operation) {
  const revisionId = state.workspace.final_script.summary.approved_revision_id;
  if (!revisionId) throw new ApiError("Approve the final script first.");
  const job = await request(topicPath(state.topicId, `/${operation}`), {
    method: "POST",
    body: {
      artifact_kind: "final_script",
      artifact_id: "final_script",
      revision_id: revisionId,
    },
  });
  await refreshJobs(false);
  toast(`${job.operation} queued.`, "success");
}

async function submitGeneration(suffix, message) {
  const options = await generationOptions();
  await request(topicPath(state.topicId, suffix), {
    method: "POST",
    body: options,
  });
  await refreshJobs(false);
  toast(message, "success");
}

async function generationOptions() {
  if (!cache.settings) {
    cache.settings = await request(topicPath(state.topicId, "/provider-settings"));
  }
  return {
    mock: cache.settings.provider === "mock",
    max_attempts: 1,
  };
}

async function loadInlineHistory(kind, artifactId) {
  const payload = await artifactRevisions(kind, artifactId);
  if (state.view === "outline") cache.outlineRevisions = payload.revisions;
  if (state.view === "scripts") cache.scriptRevisions = payload.revisions;
  if (state.view === "final") cache.finalRevisions = payload.revisions;
  await renderCurrentView();
}

async function viewInlineRevision(kind, artifactId, revisionId) {
  const revision = await request(
    artifactPath(kind, artifactId, `/revisions/${encodeURIComponent(revisionId)}`),
  );
  cache.history = {
    targetKey: `${kind}|${artifactId}`,
    revisions: (await artifactRevisions(kind, artifactId)).revisions,
    content: revision.content,
    right: revisionId,
  };
  await navigate("history");
}

async function restoreArtifact(kind, artifactId, revisionId, currentSha) {
  await request(artifactPath(kind, artifactId, "/restore"), {
    method: "POST",
    body: {
      revision_id: revisionId,
      expected_current_content_sha256: currentSha || null,
    },
  });
  setDirty(false);
  await refreshWorkspace(false);
  await renderCurrentView();
}

async function loadHistory(targetKey, render = true) {
  if (!targetKey) return;
  const [kind, artifactId] = targetKey.split("|");
  const payload = await artifactRevisions(kind, artifactId);
  cache.history = {
    targetKey,
    revisions: payload.revisions,
    left: payload.revisions[0]?.revision_id,
    right: payload.revisions.at(-1)?.revision_id,
  };
  if (render) elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

async function compareHistory() {
  const target = document.querySelector("#history-target").value;
  const [kind, artifactId] = target.split("|");
  const left = document.querySelector("#history-left").value;
  const right = document.querySelector("#history-right").value;
  if (!left || !right) throw new ApiError("Select two revisions to compare.");
  const query = new URLSearchParams({
    left_revision_id: left,
    right_revision_id: right,
  });
  const result = await request(artifactPath(kind, artifactId, `/compare?${query}`));
  cache.history = {
    ...cache.history,
    left,
    right,
    diff: result.diff,
    content: undefined,
  };
  elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

async function restoreHistory() {
  const target = document.querySelector("#history-target").value;
  const [kind, artifactId] = target.split("|");
  const revisionId = document.querySelector("#history-right").value;
  const summary = state.workspace.artifact_summaries.find(
    (item) => item.artifact_kind === kind && item.artifact_id === artifactId,
  );
  if (!window.confirm("Restore the selected revision as the current draft?")) return;
  await restoreArtifact(kind, artifactId, revisionId, summary?.content_sha256);
}

async function showHistoryRevision() {
  const target = document.querySelector("#history-target").value;
  const [kind, artifactId] = target.split("|");
  const revisionId = document.querySelector("#history-right").value;
  const revision = await request(
    artifactPath(kind, artifactId, `/revisions/${encodeURIComponent(revisionId)}`),
  );
  cache.history = {
    ...cache.history,
    right: revisionId,
    diff: null,
    content: revision.content,
  };
  elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

function selectHistoryRevision(revisionId) {
  cache.history.right = revisionId;
  elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

async function refreshJobsView() {
  await refreshJobs(false);
  elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
}

async function showJobLog(jobId) {
  cache.jobLog = await request(`/api/jobs/${encodeURIComponent(jobId)}/log`);
  elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
}

async function cancelJob(jobId) {
  await request(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
    body: {},
  });
  await refreshJobsView();
  toast("Cancellation requested.", "success");
}

async function refreshExport() {
  const [readiness, assets, exports] = await Promise.all([
    request(topicPath(state.topicId, "/export/readiness")),
    request(topicPath(state.topicId, "/assets")),
    request(topicPath(state.topicId, "/exports")),
  ]);
  cache.export = {
    readiness,
    assets,
    exports,
    selectedExport: cache.export?.selectedExport || null,
  };
  elements.main.innerHTML = renderExport(cache.export, state.workspace.scenes);
  syncAssetSceneControl();
}

function syncAssetSceneControl() {
  const kind = document.querySelector("#asset-kind")?.value;
  const scene = document.querySelector("#asset-scene");
  if (!scene) return;
  const required = ["scene_image", "scene_audio"].includes(kind);
  scene.disabled = !required;
  if (!required) scene.value = "";
}

async function importAsset() {
  const kind = document.querySelector("#asset-kind").value;
  const sceneId = document.querySelector("#asset-scene").value || null;
  const file = document.querySelector("#asset-file").files[0];
  if (!file) throw new ApiError("Choose an asset file.");
  if (["scene_image", "scene_audio"].includes(kind) && !sceneId) {
    throw new ApiError("Choose a scene for this asset.");
  }
  await uploadAsset(state.topicId, { kind, sceneId, file });
  setDirty(false);
  await refreshExport();
  toast("Asset imported.", "success");
}

async function deleteAsset(assetId) {
  if (!window.confirm("Delete this imported asset?")) return;
  await request(topicPath(state.topicId, `/assets/${assetId}`), {
    method: "DELETE",
    body: {},
  });
  await refreshExport();
  toast("Asset deleted.", "success");
}

async function saveYoutubeMetadata() {
  await request(topicPath(state.topicId, "/export/metadata"), {
    method: "PUT",
    body: {
      title: document.querySelector("#youtube-title").value,
      description: document.querySelector("#youtube-description").value,
      tags: commaList(document.querySelector("#youtube-tags").value),
    },
  });
  setDirty(false);
  await refreshExport();
  toast("Metadata saved.", "success");
}

async function saveMusicMetadata() {
  const body = {};
  for (const field of ["title", "artist", "license", "source_url", "notes"]) {
    body[field] = document.querySelector(`#music-${field.replaceAll("_", "-")}`).value;
  }
  await request(topicPath(state.topicId, "/assets/background-music"), {
    method: "PUT",
    body,
  });
  setDirty(false);
  await refreshExport();
  toast("Music metadata saved.", "success");
}

async function createExport() {
  const result = await request(topicPath(state.topicId, "/exports"), {
    method: "POST",
    body: {},
  });
  await refreshExport();
  cache.export.selectedExport = result;
  elements.main.innerHTML = renderExport(cache.export, state.workspace.scenes);
  toast("Production package created.", "success");
}

async function showExport(exportId) {
  cache.export.selectedExport = await request(
    topicPath(state.topicId, `/exports/${encodeURIComponent(exportId)}`),
  );
  elements.main.innerHTML = renderExport(cache.export, state.workspace.scenes);
}

async function refreshWorkspace(render = true) {
  if (!state.topicId) return;
  state.workspace = await request(topicPath(state.topicId, "/workspace"));
  renderChrome();
  if (render) await renderCurrentView();
}

async function refreshJobs(render = true) {
  if (!state.topicId) return;
  const payload = await request(`/api/jobs?topic_id=${encodeURIComponent(state.topicId)}`);
  state.jobs = payload.jobs;
  renderChrome();
  if (render && state.view === "jobs") {
    elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
  }
}

async function pollJobs() {
  if (polling || !state.topicId) return;
  polling = true;
  try {
    const payload = await request(`/api/jobs?topic_id=${encodeURIComponent(state.topicId)}`);
    const newTerminal = payload.jobs.filter(
      (job) => isTerminalJob(job) && !state.lastTerminalJobIds.has(job.job_id),
    );
    state.jobs = payload.jobs;
    for (const job of payload.jobs.filter(isTerminalJob)) {
      state.lastTerminalJobIds.add(job.job_id);
    }
    setConnection(true);
    renderChrome();
    if (state.view === "jobs" && !state.dirty) {
      elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
    }
    if (newTerminal.length && !state.dirty && state.view !== "jobs") {
      await refreshWorkspace(false);
      await renderCurrentView();
      const failed = newTerminal.filter((job) => job.status === "FAILED");
      toast(
        failed.length
          ? `${failed.length} job${failed.length === 1 ? "" : "s"} failed.`
          : "Generation completed.",
        failed.length ? "error" : "success",
      );
    }
  } catch (error) {
    if (error instanceof ApiError && error.code === "NETWORK_ERROR") {
      setConnection(false);
    }
  } finally {
    polling = false;
  }
}

function draftRequest(content, summary) {
  return {
    content,
    expected_content_sha256: summary.content_sha256 || "0".repeat(64),
    editor_state: { source: "browser" },
  };
}

function approvalRequest(summary) {
  if (summary.draft_exists) {
    return {
      expected_current_content_sha256: summary.content_sha256,
      approved_by: "browser",
    };
  }
  return {
    revision_id: summary.approved_revision_id || summary.active_target_id,
    approved_by: "browser",
  };
}

async function artifactRevisions(kind, artifactId) {
  return request(artifactPath(kind, artifactId, "/revisions"));
}

function artifactPath(kind, artifactId, suffix) {
  return topicPath(
    state.topicId,
    `/artifacts/${encodeURIComponent(kind)}/${encodeURIComponent(artifactId)}${suffix}`,
  );
}

function readPromptVariables(schema) {
  const result = {};
  for (const input of document.querySelectorAll(".prompt-variable")) {
    const definition = schema[input.dataset.variable] || {};
    const value = input.value;
    if (!value && definition.required === false) continue;
    result[input.dataset.variable] = coerceVariable(value, definition.type);
  }
  return result;
}

function coerceVariable(value, type) {
  if (type === "integer") return integerValue(value, "Prompt variable");
  if (type === "number") {
    const number = Number(value);
    if (!Number.isFinite(number)) throw new ApiError("Prompt variable must be a number.");
    return number;
  }
  if (type === "boolean") return ["true", "1", "yes"].includes(value.toLowerCase());
  if (type === "object" || type === "array") {
    try {
      return JSON.parse(value);
    } catch {
      throw new ApiError("Structured prompt variables must be valid JSON.");
    }
  }
  return value;
}

function parseJsonInput(selector, label) {
  try {
    const value = JSON.parse(document.querySelector(selector).value);
    if (!value || typeof value !== "object" || Array.isArray(value)) {
      throw new Error("expected object");
    }
    return value;
  } catch (error) {
    throw new ApiError(`${label} must be valid JSON object: ${error.message}`);
  }
}

function integerValue(value, label) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 0) {
    throw new ApiError(`${label} must be a non-negative integer.`);
  }
  return parsed;
}

function commaList(value) {
  return String(value)
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function lines(value) {
  return String(value)
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function isTerminalJob(job) {
  return ["SUCCEEDED", "FAILED", "CANCELLED"].includes(job.status);
}

function updateLiveCounts(value) {
  const text = String(value);
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const duration = Math.ceil((words / 150) * 60);
  document.querySelector("[data-live-words]")?.replaceChildren(String(words));
  document
    .querySelector("[data-live-characters]")
    ?.replaceChildren(String(text.length));
  document
    .querySelector("[data-live-duration]")
    ?.replaceChildren(formatLiveDuration(duration));
}

function formatLiveDuration(seconds) {
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function setConnection(connected) {
  elements.connection.textContent = connected ? "Local" : "Offline";
  elements.connection.classList.toggle("offline", !connected);
}

async function runAction(callback) {
  try {
    await callback();
    setConnection(true);
  } catch (error) {
    if (error instanceof ApiError && error.code === "NETWORK_ERROR") {
      setConnection(false);
    }
    toast(errorMessage(error), "error", 6500);
  }
}

function errorMessage(error) {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return `${error.message} Refresh the view before saving again.`;
    }
    return error.message;
  }
  return error instanceof Error ? error.message : String(error);
}

function toast(message, kind = "", timeout = 3600) {
  const node = document.createElement("div");
  node.className = `toast ${kind}`;
  node.textContent = message;
  elements.toastRegion.append(node);
  window.setTimeout(() => node.remove(), timeout);
}
