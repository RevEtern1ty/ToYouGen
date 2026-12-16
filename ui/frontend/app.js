// Connect workspace actions, asynchronous jobs and browser navigation.
import {
  ApiError,
  request,
  topicPath,
  uploadAudio,
  uploadAsset,
  uploadSource,
  uploadThumbnail,
  uploadVisual,
} from "./api.js";
import {
  applyStaticTranslations,
  getLocale,
  initI18n,
  setLocale,
  t,
} from "./i18n.js";
import {
  GLOBAL_VIEWS,
  artifactStatus,
  guardUnsaved,
  rememberWorkspace,
  restoreWorkspaceChoice,
  saveDraftAndRefresh,
  setDirty,
  state,
} from "./state.js";
import {
  renderContext,
  renderAppSettings,
  renderAudio,
  renderBackups,
  renderDoctor,
  renderExport,
  renderFailure,
  renderFinal,
  renderHistory,
  renderHelpCenter,
  renderJobs,
  renderLoading,
  renderNavigation,
  renderOutline,
  renderProjectOverview,
  renderProjectRail,
  renderProjects,
  renderPrompts,
  renderQuality,
  renderRender,
  renderScenes,
  renderScripts,
  renderSettings,
  renderSources,
  renderStageGuide,
  renderDemoGuide,
  renderVisuals,
} from "./views.js";
import {
  FIRST_VIDEO_STEPS,
  readTutorialProgress,
  renderFirstVideoGuide,
  restartTutorial,
  writeTutorialProgress,
} from "./tutorial.js";
import {
  handleRepurposeAction,
  loadRepurposeStudio,
  renderRepurposeStudio,
} from "./repurpose.js";

const elements = {
  projectList: document.querySelector("#project-list"),
  workspaceNav: document.querySelector("#workspace-nav"),
  main: document.querySelector("#main-view"),
  crumb: document.querySelector("#project-crumb"),
  connection: document.querySelector("#connection-state"),
  appVersion: document.querySelector("#app-version"),
  saveStatus: document.querySelector("#save-status"),
  jobCount: document.querySelector("#job-count"),
  toastRegion: document.querySelector("#toast-region"),
  projectDialog: document.querySelector("#project-dialog"),
  projectForm: document.querySelector("#project-form"),
  assemblyDialog: document.querySelector("#assembly-dialog"),
  recoveryDialog: document.querySelector("#recovery-dialog"),
  recoveryMessage: document.querySelector("#recovery-message"),
  tutorialDialog: document.querySelector("#first-video-guide-dialog"),
  tutorialContent: document.querySelector("#first-video-guide-content"),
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
  sources: null,
  operatorSettings: null,
  providerQualification: null,
  diagnostics: null,
  recovery: null,
  backups: [],
  selectedBackup: null,
  health: null,
  operatorLogs: null,
  finalSearch: "",
  audio: null,
  audioPreview: null,
  visuals: null,
  visualPromptPreviews: {},
  render: null,
  renderLog: null,
  renderPlan: null,
};
let polling = false;
let pollTimer = null;
let pollFailureCount = 0;
let autosaveTimer = null;
let autosaving = false;
let draftSaveInProgress = false;
let pendingRecoveryBuffer = null;
let tutorialProgress = readTutorialProgress();
const JOB_POLL_DELAYS_MS = Object.freeze({
  ACTIVE: 1500,
  IDLE: 15000,
  HIDDEN: 60000,
  MAX_BACKOFF: 60000,
});
const JOB_POLL_LEASE_MS = 20000;
const JOB_POLL_LEASE_PREFIX = "toyougen.jobs.poll-lease.";
const JOB_POLL_OWNER_ID = globalThis.crypto?.randomUUID?.()
  || `tab-${Date.now()}-${Math.random().toString(16).slice(2)}`;

window.addEventListener("beforeunload", (event) => {
  if (!state.dirty) return;
  event.preventDefault();
  event.returnValue = "";
});

document.addEventListener("input", (event) => {
  if (event.target.id === "project-search") {
    state.projectSearch = event.target.value;
    renderProjectPage();
    document.querySelector("#project-search")?.focus();
    return;
  }
  if (["setting-text-endpoint", "project-setting-endpoint"].includes(event.target.id)) {
    const consent = document.querySelector(
      event.target.id === "setting-text-endpoint"
        ? "#setting-text-remote-consent"
        : "#project-setting-remote-consent",
    );
    if (consent) consent.checked = false;
    updateRemoteHostPreview(event.target.id === "project-setting-endpoint");
  }
  if (event.target.matches("[data-dirty='true']")) {
    setDirty(true);
    setSaveStatus(t("save.unsaved"), "unsaved");
    persistRecoveryBuffer();
    scheduleAutosave();
  }
  updateRepurposeListingCounters(event.target);
  if (event.target.id === "script-narration") updateLiveCounts(event.target.value);
  if (event.target.id === "final-editor") updateLiveCounts(event.target.value);
});

document.addEventListener("change", (event) => {
  if (event.target.matches("[data-dirty='true']")) {
    setDirty(true);
    setSaveStatus(t("save.unsaved"), "unsaved");
  }
  if (event.target.id === "setting-interface-language") {
    void runAction(() => changeLocale(event.target.value));
    return;
  }
  if (event.target.id === "history-target") {
    void runAction(() => loadHistory(event.target.value));
  }
  if (event.target.id === "asset-kind") syncAssetSceneControl();
  if (["setting-text-provider", "project-setting-provider"].includes(event.target.id)) {
    syncTextProviderDefaults(event.target.id);
  }
  if (["setting-tts-provider", "project-tts-provider", "audio-provider"].includes(event.target.id)) {
    syncTtsProviderDefaults(event.target.id);
  }
  if (event.target.id === "project-setting-scene-mode") {
    const fixed = document.querySelector("#project-setting-fixed-scenes");
    if (fixed) fixed.disabled = event.target.value !== "fixed";
  }
  if (event.target.id === "project-status-filter") {
    state.projectStatusFilter = event.target.value;
    renderProjectPage();
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) releaseJobPollLease();
  scheduleJobPoll(document.hidden ? JOB_POLL_DELAYS_MS.HIDDEN : 0);
});

window.addEventListener("pagehide", releaseJobPollLease);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  const repurposeTourClose = document.querySelector(
    ".repurpose-tutorial [data-action='repurpose-tutorial-close']",
  );
  if (!repurposeTourClose) return;
  event.preventDefault();
  repurposeTourClose.click();
});

const stageGuideObserver = new MutationObserver(ensureStageGuide);
stageGuideObserver.observe(elements.main, { childList: true });

function syncTextProviderDefaults(providerControlId) {
  const project = providerControlId === "project-setting-provider";
  const provider = value(`#${providerControlId}`);
  const endpoint = document.querySelector(
    project ? "#project-setting-endpoint" : "#setting-text-endpoint",
  );
  const model = document.querySelector(
    project ? "#project-setting-model" : "#setting-text-model",
  );
  const consent = document.querySelector(
    project ? "#project-setting-remote-consent" : "#setting-text-remote-consent",
  );
  if (!endpoint || !model) return;
  if (provider === "openai") {
    endpoint.value = "https://api.openai.com/v1/responses";
    if (!model.value || model.value.startsWith("llama")) model.value = "gpt-5.6-sol";
  } else if (provider === "local_http") {
    if (endpoint.value.includes("api.openai.com")) {
      endpoint.value = "http://localhost:11434/api/generate";
    }
    if (!model.value || model.value.startsWith("gpt-")) model.value = "llama3.1:8b";
  }
  if (consent) {
    consent.checked = false;
    consent.disabled = !["remote_http", "openai"].includes(provider);
  }
  updateRemoteHostPreview(project);
}

function updateRemoteHostPreview(project) {
  const endpoint = document.querySelector(
    project ? "#project-setting-endpoint" : "#setting-text-endpoint",
  );
  const preview = document.querySelector(
    project ? "#project-remote-host-preview" : "#setting-remote-host-preview",
  );
  if (!endpoint || !preview) return;
  try {
    preview.textContent = new URL(endpoint.value).hostname || "invalid endpoint";
  } catch (_error) {
    preview.textContent = "invalid endpoint";
  }
}

function syncTtsProviderDefaults(providerControlId) {
  const provider = value(`#${providerControlId}`);
  if (providerControlId === "setting-tts-provider") {
    const endpoint = document.querySelector("#setting-tts-endpoint");
    const model = document.querySelector("#setting-tts-model");
    if (provider === "elevenlabs") {
      endpoint.value = "https://api.elevenlabs.io/v1";
      if (!model.value || model.value.startsWith("mock")) {
        model.value = "eleven_multilingual_v2";
      }
    } else if (endpoint.value.includes("elevenlabs.io")) {
      endpoint.value = "";
    }
    return;
  }
  const project = providerControlId === "project-tts-provider";
  const model = document.querySelector(
    project ? "#project-tts-model" : "#audio-model",
  );
  const output = document.querySelector(
    project ? "#project-tts-output-format" : "#audio-output-format",
  );
  if (provider === "elevenlabs") {
    if (!model.value || model.value.startsWith("mock")) {
      model.value = "eleven_multilingual_v2";
    }
    if (!output.value || output.value.startsWith("wav")) {
      output.value = "pcm_44100";
    }
  } else if (provider === "mock") {
    if (!model.value || model.value.startsWith("eleven")) {
      model.value = "mock-narrator-v1";
    }
    if (!output.value || output.value.startsWith("pcm")) {
      output.value = "wav_44100";
    }
  }
}

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  event.preventDefault();
  void runAction(() => handleAction(button.dataset.action, button), button);
});

elements.projectForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void runAction(createProject);
});

void initialize();

async function initialize() {
  await initI18n();
  [cache.operatorSettings, cache.diagnostics, cache.health] = await Promise.all([
    request("/api/operator/settings"),
    request("/api/operator/diagnostics"),
    request("/api/operator/health"),
  ]);
  elements.appVersion.textContent = `v${cache.health.release.version}`;
  state.demoTopicId = cache.health.demo_topic_id;
  await loadProjects();
  const sample = state.projects.find((project) => project.topic_id === state.demoTopicId);
  const remembered = restoreWorkspaceChoice();
  const rememberedProject = state.projects.find(
    (project) => project.topic_id === remembered.topicId,
  );
  if (remembered.topicId && rememberedProject && !rememberedProject.error) {
    await openProject(remembered.topicId, remembered.view);
  } else if (sample && !sample.error && !sample.archived) {
    await openProject(sample.topic_id, "outline");
  } else if (cache.diagnostics.first_run) {
    state.view = "doctor";
    rememberWorkspace();
    await renderCurrentView();
  } else {
    state.topicId = null;
    state.workspace = null;
    state.workflow = null;
    state.view = "projects";
    rememberWorkspace();
    renderChrome();
    renderProjectPage();
  }
  scheduleJobPoll();
}

async function loadProjects() {
  const payload = await request("/api/projects");
  state.projects = payload.projects;
  state.registryError = payload.registry_error || null;
  setConnection(true);
  renderChrome();
}

async function openProject(topicId, preferredView = "overview") {
  if (!guardUnsaved()) return;
  if (state.topicId && state.topicId !== topicId) releaseJobPollLease();
  cancelAutosave();
  clearRecoveryBuffer();
  setDirty(false);
  elements.main.innerHTML = renderLoading();
  const production = await request(topicPath(topicId, "/production"));
  state.topicId = topicId;
  applyProductionSnapshot(production);
  state.view = preferredView === "projects" ? "context" : preferredView;
  state.sceneId = state.workspace.scenes.scenes[0]?.scene_id || null;
  state.scriptSceneId = state.sceneId;
  state.lastTerminalJobIds = new Set(
    state.jobs.filter(isTerminalJob).map((job) => job.job_id),
  );
  clearCache();
  rememberWorkspace();
  renderChrome();
  await renderCurrentView();
  scheduleJobPoll();
}

function clearCache() {
  const operatorSettings = cache.operatorSettings;
  for (const key of Object.keys(cache)) {
    cache[key] = key.endsWith("Revisions") ? [] : null;
  }
  cache.operatorSettings = operatorSettings;
  cache.backups = [];
  cache.finalSearch = "";
  cache.visualPromptPreviews = {};
}

function renderChrome() {
  const projectMode = GLOBAL_VIEWS.has(state.view) || !state.topicId;
  document.querySelector(".workspace-shell").classList.toggle(
    "project-mode",
    projectMode,
  );
  elements.projectList.innerHTML = renderProjectRail(
    state.projects.filter((project) => !project.archived),
    state.topicId,
  );
  elements.workspaceNav.innerHTML = renderNavigation(
    state.view,
    state.workspace,
    state.workflow,
  );
  const project = state.projects.find((item) => item.topic_id === state.topicId);
  elements.crumb.textContent = project && !projectMode
    ? `${project.title} / ${state.view.replaceAll("_", " ")}`
    : globalViewTitle(state.view);
  const activeJobs = state.jobs.filter(
    (job) => !isTerminalJob(job),
  ).length;
  elements.jobCount.textContent = String(activeJobs);
}

async function renderCurrentView() {
  renderChrome();
  elements.main.scrollTop = 0;
  if (state.view === "projects") {
    renderProjectPage();
    return;
  }
  if (state.view === "help") {
    elements.main.innerHTML = renderHelpCenter();
    elements.main.focus({ preventScroll: true });
    return;
  }
  if (state.view === "overview") {
    const project = state.projects.find((item) => item.topic_id === state.topicId);
    elements.main.innerHTML = renderProjectOverview(
      project,
      state.workspace,
      state.workflow,
      state.projectSpec,
    );
    elements.main.focus({ preventScroll: true });
    return;
  }
  if (state.view === "doctor") {
    [cache.diagnostics, cache.recovery, cache.operatorLogs] = await Promise.all([
      request("/api/operator/diagnostics"),
      request("/api/operator/recovery"),
      request("/api/operator/logs"),
    ]);
    elements.main.innerHTML = renderDoctor(
      cache.diagnostics,
      cache.recovery,
      cache.operatorLogs,
    );
    return;
  }
  if (state.view === "app_settings") {
    [cache.operatorSettings, cache.providerQualification] = await Promise.all([
      request("/api/operator/settings"),
      request("/api/operator/provider-qualification"),
    ]);
    elements.main.innerHTML = renderAppSettings(
      cache.operatorSettings,
      cache.providerQualification,
      state.settingsTab,
      cache.diagnostics,
    );
    return;
  }
  if (state.view === "backups") {
    const payload = await request("/api/operator/backups");
    cache.backups = payload.backups;
    elements.main.innerHTML = renderBackups(
      cache.backups,
      state.projects,
      cache.selectedBackup,
    );
    return;
  }
  if (!state.topicId || !state.workspace) {
    state.view = "projects";
    renderChrome();
    renderProjectPage();
    return;
  }
  elements.main.innerHTML = renderLoading();
  try {
    if (state.view === "context") {
      cache.context = await request(topicPath(state.topicId, "/context"));
      elements.main.innerHTML = renderContext(cache.context);
    } else if (state.view === "sources") {
      cache.sources = await request(topicPath(state.topicId, "/sources"));
      elements.main.innerHTML = renderSources(cache.sources);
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
    } else if (state.view === "audio") {
      await refreshAudio();
    } else if (state.view === "visuals") {
      await refreshVisuals();
    } else if (state.view === "render") {
      await refreshRender();
    } else if (state.view === "repurpose") {
      await loadRepurposeStudio(state.topicId);
      elements.main.innerHTML = renderRepurposeStudio();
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
    restoreRecoveryBuffer();
    elements.main.focus({ preventScroll: true });
  } catch (error) {
    elements.main.innerHTML = renderFailure(errorMessage(error));
    throw error;
  }
}

async function handleAction(action, button) {
  const actions = {
    "set-locale": () => changeLocale(button.dataset.locale),
    "show-projects": showProjects,
    "open-global": () => openGlobalView(button.dataset.view),
    "create-project": openCreateProjectDialog,
    "start-first-video-guide": openFirstVideoGuide,
    "tutorial-close": () => elements.tutorialDialog.close(),
    "tutorial-skip": skipFirstVideoGuide,
    "tutorial-previous": () => changeTutorialStep(-1),
    "tutorial-next": () => changeTutorialStep(1),
    "tutorial-go": () => goToTutorialStep(button.dataset.view, button.dataset.needsProject === "true"),
    "tutorial-restart": restartFirstVideoGuide,
    "learn-stage": () => openStageHelp(button.dataset.stage),
    "close-project-dialog": () => elements.projectDialog.close(),
    "open-project": () => openProject(button.dataset.topicId),
    "delete-project": () => deleteProject(button.dataset.topicId),
    "rename-project": () => renameProject(button.dataset.topicId, button.dataset.title),
    "duplicate-project": () => duplicateProject(button.dataset.topicId, button.dataset.title),
    "archive-project": () => archiveProject(button.dataset.topicId),
    "unarchive-project": () => unarchiveProject(button.dataset.topicId),
    "backup-project": () => backupProject(button.dataset.topicId),
    "safe-delete-project": () => safeDeleteProject(button.dataset.topicId),
    "save-app-settings": saveAppSettings,
    "settings-tab": () => changeSettingsTab(button.dataset.tab),
    "open-known-folder": () => openKnownFolder(button.dataset.folder),
    "save-project-settings": saveProjectSettings,
    "run-diagnostics": () => openGlobalView("doctor"),
    "run-migration": runMigration,
    "open-support-bundle": openSupportBundleDialog,
    "close-support-bundle": closeSupportBundleDialog,
    "create-support-bundle": exportSupportBundle,
    "detect-media-tools": detectMediaTools,
    "browse-media-tools": browseMediaTools,
    "open-ffmpeg-help": () => openStageHelp("render"),
    "rebuild-registry": rebuildRegistry,
    "repair-issue": () => repairIssue(button.dataset.issueId),
    "archive-issue": () => archiveIssue(button.dataset.issueId),
    "detach-project": () => detachProject(button.dataset.topicId),
    "restore-recovery-move": () => restoreRecoveryMove(button.dataset.moveId),
    "create-project-backup": createProjectBackup,
    "create-all-backup": createAllBackup,
    "inspect-backup": () => inspectBackup(button.dataset.backupId),
    "restore-backup": () => restoreBackup(button.dataset.backupId),
    "restore-local-buffer": restorePendingRecoveryBuffer,
    "discard-local-buffer": discardPendingRecoveryBuffer,
    navigate: () => navigate(button.dataset.view),
    refresh: refreshAll,
    "open-jobs": () => navigate("jobs"),
    "save-context": saveContext,
    "add-paste-source": addPasteSource,
    "import-source": importSourceFile,
    "save-source": () => saveSource(button.dataset.sourceId),
    "select-prompt-stage": () => selectPromptStage(button.dataset.stage),
    "prompt-mode": () => changePromptMode(button.dataset.mode),
    "save-prompt": savePrompt,
    "preview-prompt": previewPrompt,
    "load-prompt-history": loadPromptHistory,
    "compare-prompt": () => comparePrompt(button.dataset.revisionId),
    "restore-prompt": () => restorePrompt(button.dataset.revisionId),
    "reset-prompt": resetPrompt,
    "generate-outline": () => submitGeneration("/regenerate/outline", t("toast.outline_queued")),
    "save-outline": saveOutline,
    "approve-outline": approveOutline,
    "outline-mode": () => changeOutlineMode(button.dataset.mode),
    "add-outline-section": addOutlineSection,
    "remove-outline-section": () => removeOutlineSection(Number(button.dataset.index)),
    "generate-scenes": () => submitGeneration("/generate/scenes", t("toast.scenes_queued")),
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
    "analyze-content-quality": () => submitQuality("content-quality"),
    "save-editorial-review": saveEditorialReview,
    "save-audio-profile": saveAudioProfile,
    "generate-missing-audio": () => generateAudio("missing"),
    "generate-selected-audio": () => generateAudio("selected"),
    "regenerate-selected-audio": () => generateAudio("regenerate"),
    "replace-scene-audio": () => replaceSceneAudio(button.dataset.sceneId),
    "approve-scene-audio": () => approveSceneAudio(button.dataset.sceneId),
    "save-pronunciation": savePronunciation,
    "add-pronunciation": addPronunciation,
    "remove-pronunciation": () => removePronunciation(Number(button.dataset.index)),
    "preview-pronunciation": previewPronunciation,
    "build-audio-manifest": buildAudioManifest,
    "generate-visual-prompts": generateVisualPrompts,
    "preview-visual-prompt": () => previewVisualPrompt(button.dataset.sceneId),
    "save-visual-prompt": () => saveVisualPrompt(button.dataset.sceneId),
    "generate-missing-visuals": () => generateVisuals("missing"),
    "generate-selected-visuals": () => generateVisuals("selected"),
    "import-scene-visual": () => importSceneVisual(
      button.dataset.sceneId,
      button.dataset.slotKind,
    ),
    "approve-scene-visual": () => approveSceneVisual(
      button.dataset.sceneId,
      button.dataset.slotKind,
    ),
    "detach-scene-visual": () => detachSceneVisual(
      button.dataset.sceneId,
      button.dataset.slotKind,
      button.dataset.approved === "true",
    ),
    "build-visual-manifest": buildVisualManifest,
    "generate-thumbnail": generateThumbnail,
    "import-thumbnail": importThumbnail,
    "approve-thumbnail": approveThumbnail,
    "save-thumbnail-promise-review": saveThumbnailPromiseReview,
    "preview-render-plan": previewRenderPlan,
    "start-render": startRender,
    "cancel-render-job": () => cancelRenderJob(button.dataset.jobId),
    "show-render-log": () => showRenderLog(button.dataset.jobId),
    "play-final-video": playFinalVideo,
    "open-final-video": () => openFinalVideo(false),
    "open-final-video-folder": () => openFinalVideo(true),
    "go-new-render": () => navigate("render"),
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
    "delete-history-revision": () => deleteHistoryRevision(button.dataset.revisionId),
    "set-history-visibility": () => setHistoryVisibility(
      button.dataset.revisionId,
      button.dataset.hidden === "true",
    ),
    "preview-history-cleanup": previewHistoryCleanup,
    "cancel-history-cleanup": cancelHistoryCleanup,
    "execute-history-cleanup": executeHistoryCleanup,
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
  if (handler) {
    await handler();
    return;
  }
  await handleRepurposeAction(action, button, {
    render: async () => {
      elements.main.innerHTML = renderRepurposeStudio();
      renderChrome();
    },
    toast,
    guard: guardUnsaved,
    markClean: markSaved,
    markDirty: () => {
      setDirty(true);
      setSaveStatus(t("save.unsaved"), "unsaved");
    },
  });
}

function updateRepurposeListingCounters(target) {
  if (target?.id === "repurpose-listing-title") {
    const counter = document.querySelector("#repurpose-listing-title-count");
    if (counter) counter.textContent = `${target.value.length}/140`;
  }
  if (target?.id === "repurpose-listing-summary") {
    const counter = document.querySelector("#repurpose-listing-summary-count");
    if (counter) counter.textContent = `${target.value.length}/240`;
  }
  if (target?.id === "repurpose-listing-tags") {
    const tags = target.value.split(",").map((item) => item.trim()).filter(Boolean);
    const duplicates = tags.length - new Set(tags.map((item) => item.toLocaleLowerCase())).size;
    const counter = document.querySelector("#repurpose-listing-tags-count");
    if (counter) counter.textContent = `${t("repurpose.listing.tag_count", { count: tags.length, max: 13 })}${duplicates ? ` · ${t("repurpose.listing.duplicate_tags", { count: duplicates })}` : ""}`;
  }
}

function showProjects() {
  if (!guardUnsaved()) return;
  cancelAutosave();
  clearRecoveryBuffer();
  setDirty(false);
  state.view = "projects";
  rememberWorkspace();
  renderChrome();
  renderProjectPage();
}

async function exportSupportBundle() {
  await request("/api/operator/support-bundle", {
    method: "POST",
    body: {
      include_diagnostics: Boolean(
        document.querySelector("#support-include-diagnostics")?.checked,
      ),
      include_logs: Boolean(document.querySelector("#support-include-logs")?.checked),
      anonymize_paths: Boolean(
        document.querySelector("#support-anonymize-paths")?.checked,
      ),
    },
  });
  closeSupportBundleDialog();
  toast(t("doctor.support.done"), "success");
  await openGlobalView("doctor");
}

function openSupportBundleDialog() {
  document.querySelector("#support-bundle-dialog")?.showModal();
}

function closeSupportBundleDialog() {
  document.querySelector("#support-bundle-dialog")?.close();
}

async function detectMediaTools() {
  const result = await request("/api/operator/media-tools/detect", {
    method: "POST",
    body: {},
  });
  await refreshOperatorViews();
  const ready = result.status === "READY";
  toast(
    t(ready ? "doctor.ffmpeg.detected" : "doctor.ffmpeg.not_found"),
    ready ? "success" : "warning",
  );
}

async function browseMediaTools() {
  const result = await request("/api/operator/media-tools/browse", {
    method: "POST",
    body: {},
  });
  if (result.status === "CANCELLED") return;
  await refreshOperatorViews();
  toast(t("doctor.ffmpeg.detected"), "success");
}

async function refreshOperatorViews() {
  [cache.operatorSettings, cache.diagnostics, cache.providerQualification] = await Promise.all([
    request("/api/operator/settings"),
    request("/api/operator/diagnostics"),
    request("/api/operator/provider-qualification"),
  ]);
  await renderCurrentView();
}

function renderProjectPage() {
  elements.main.innerHTML = renderProjects(state.projects, {
    search: state.projectSearch,
    statusFilter: state.projectStatusFilter,
    registryError: state.registryError,
  });
}

function globalViewTitle(view) {
  return {
    projects: t("header.projects"),
    help: t("header.help"),
    doctor: t("header.doctor"),
    backups: t("header.backups"),
    app_settings: t("header.settings"),
  }[view] || t("header.projects");
}

function openCreateProjectDialog() {
  const defaults = cache.operatorSettings?.settings;
  if (defaults) {
    elements.projectForm.elements.language.value = getLocale() === "ru"
      ? "Russian"
      : defaults.default_language;
    elements.projectForm.elements.style.value = defaults.default_channel_style;
    elements.projectForm.elements.target_duration_minutes.value = String(
      Math.round(defaults.default_target_duration_sec / 60),
    );
  }
  applyStaticTranslations(elements.projectDialog);
  elements.projectDialog.showModal();
}

async function changeLocale(locale) {
  await setLocale(locale);
  renderChrome();
  await renderCurrentView();
  if (elements.tutorialDialog.open) renderTutorialDialog();
}

function renderTutorialDialog() {
  elements.tutorialContent.innerHTML = renderFirstVideoGuide(
    tutorialProgress,
    Boolean(state.topicId),
  );
}

function openFirstVideoGuide() {
  tutorialProgress = readTutorialProgress();
  renderTutorialDialog();
  if (!elements.tutorialDialog.open) elements.tutorialDialog.showModal();
}

function changeTutorialStep(direction) {
  const nextStep = tutorialProgress.step + direction;
  if (nextStep >= FIRST_VIDEO_STEPS.length) {
    tutorialProgress = { ...tutorialProgress, completed: true, skipped: false };
    writeTutorialProgress(tutorialProgress);
    elements.tutorialDialog.close();
    toast(t("tutorial.completed"), "success", 5200);
    return;
  }
  tutorialProgress = {
    step: Math.min(Math.max(nextStep, 0), FIRST_VIDEO_STEPS.length - 1),
    completed: false,
    skipped: false,
  };
  writeTutorialProgress(tutorialProgress);
  renderTutorialDialog();
}

function skipFirstVideoGuide() {
  tutorialProgress = { ...tutorialProgress, skipped: true };
  writeTutorialProgress(tutorialProgress);
  elements.tutorialDialog.close();
  toast(t("tutorial.skipped"));
}

function restartFirstVideoGuide() {
  tutorialProgress = restartTutorial();
  renderTutorialDialog();
}

async function goToTutorialStep(view, needsProject) {
  elements.tutorialDialog.close();
  if (!state.topicId && (needsProject || view === "overview")) {
    openCreateProjectDialog();
    return;
  }
  await navigate(view);
}

async function openGlobalView(view) {
  if (!GLOBAL_VIEWS.has(view) || !guardUnsaved()) return;
  cancelAutosave();
  clearRecoveryBuffer();
  setDirty(false);
  state.view = view;
  rememberWorkspace();
  await renderCurrentView();
}

function changeSettingsTab(tab) {
  state.settingsTab = ["basic", "advanced", "privacy"].includes(tab)
    ? tab
    : "basic";
  elements.main.innerHTML = renderAppSettings(
    cache.operatorSettings,
    cache.providerQualification,
    state.settingsTab,
    cache.diagnostics,
  );
  elements.main.scrollTop = 0;
}

async function openKnownFolder(folder) {
  await request("/api/operator/folders/open", {
    method: "POST",
    body: { folder },
  });
  toast(t("settings.folder.opened"), "success");
}

async function openStageHelp(stage) {
  await openGlobalView("help");
  const article = document.querySelector(`#help-${CSS.escape(stage)}`);
  article?.scrollIntoView({ behavior: "smooth", block: "start" });
  article?.querySelector("h2")?.focus?.({ preventScroll: true });
}

function ensureStageGuide() {
  if (!state.topicId || GLOBAL_VIEWS.has(state.view) || state.view === "overview") return;
  const view = elements.main.querySelector(":scope > .view");
  if (!view || view.querySelector(":scope > .stage-guide")) return;
  const sample = state.topicId === state.demoTopicId && state.view === "outline";
  const summary = state.workspace?.outline?.summary;
  const guide = sample && summary?.available && !summary.draft_stale && !summary.approval_stale
    ? renderDemoGuide(summary)
    : renderStageGuide(state.workflow, state.view);
  view.insertAdjacentHTML("afterbegin", guide);
}

async function navigate(view) {
  if (!guardUnsaved()) return;
  setDirty(false);
  cancelAutosave();
  clearRecoveryBuffer();
  state.view = view;
  rememberWorkspace();
  await renderCurrentView();
}

async function refreshAll() {
  if (!guardUnsaved()) return;
  setDirty(false);
  clearRecoveryBuffer();
  await loadProjects();
  if (state.topicId) await refreshWorkspace();
  await renderCurrentView();
  toast(t("toast.refreshed"), "success");
}

async function createProject() {
  const form = new FormData(elements.projectForm);
  const topic = String(form.get("topic") || "").trim();
  const note = String(form.get("note") || "").trim();
  const project = await request("/api/projects", {
    method: "POST",
    body: {
      title: form.get("title"),
      target_audience: form.get("audience") || null,
      language: form.get("language"),
      style: form.get("style"),
      target_duration_sec: integerValue(
        form.get("target_duration_minutes"),
        "Target duration",
      ) * 60,
      context: [topic, note].filter(Boolean).join("\n\n"),
    },
  });
  elements.projectDialog.close();
  elements.projectForm.reset();
  await loadProjects();
  await openProject(project.topic_id, "overview");
  toast(t("projects.created"), "success", 5200);
}

async function renameProject(topicId, currentTitle) {
  const title = window.prompt(t("projects.card.rename"), currentTitle || "");
  if (!title?.trim()) return;
  await request(`/api/projects/${encodeURIComponent(topicId)}/title`, {
    method: "PUT",
    body: { title: title.trim() },
  });
  await loadProjects();
  renderProjectPage();
  toast(t("projects.renamed"), "success");
}

async function duplicateProject(topicId, currentTitle) {
  const title = window.prompt(
    t("projects.duplicate.prompt"),
    `${currentTitle || t("project.new.title")} ${t("projects.duplicate.copy_suffix")}`,
  );
  if (!title?.trim()) return;
  const project = await request(`/api/projects/${encodeURIComponent(topicId)}/duplicate`, {
    method: "POST",
    body: { title: title.trim() },
  });
  await loadProjects();
  renderProjectPage();
  toast(t("projects.duplicated"), "success");
}

async function archiveProject(topicId) {
  if (!topicId || !window.confirm(t("projects.archive.confirm", { id: topicId }))) return;
  await request(`/api/projects/${encodeURIComponent(topicId)}/archive`, {
    method: "POST",
    body: {},
  });
  await loadProjects();
  await renderCurrentView();
  toast(t("projects.archived"), "success");
}

async function unarchiveProject(topicId) {
  await request(`/api/projects/${encodeURIComponent(topicId)}/unarchive`, {
    method: "POST",
    body: { status: "draft" },
  });
  await loadProjects();
  renderProjectPage();
  toast(t("projects.unarchived"), "success");
}

async function backupProject(topicId) {
  const backup = await request("/api/operator/backups", {
    method: "POST",
    body: { scope: "project", topic_id: topicId, include_exports: false },
  });
  toast(t("projects.backup_created", { id: backup.backup_id }), "success", 6500);
}

async function safeDeleteProject(topicId) {
  if (!topicId) return;
  const confirmation = window.prompt(
    t("projects.safe_delete.prompt", { id: topicId }),
  );
  if (confirmation === null) return;
  await request("/api/operator/recovery/action", {
    method: "POST",
    body: { action: "delete_safely", topic_id: topicId, confirmation },
  });
  if (state.topicId === topicId) {
    releaseJobPollLease();
    state.topicId = null;
    state.workspace = null;
    state.workflow = null;
    state.jobs = [];
    state.view = "projects";
    setDirty(false);
  }
  await loadProjects();
  renderChrome();
  renderProjectPage();
  toast(t("projects.safe_deleted"), "success");
}

async function saveAppSettings() {
  const payload = {
    data_dir: value("#setting-data-dir"),
    output_dir: value("#setting-output-dir"),
    export_dir: value("#setting-export-dir"),
    backup_dir: value("#setting-backup-dir"),
    text_provider: value("#setting-text-provider"),
    text_model: value("#setting-text-model"),
    text_endpoint: value("#setting-text-endpoint"),
    text_remote_consent: Boolean(
      document.querySelector("#setting-text-remote-consent")?.checked,
    ),
    text_timeout_sec: integerValue(value("#setting-text-timeout-sec"), "Text timeout"),
    retry_count: integerValue(value("#setting-retry-count"), "Retry count"),
    default_language: value("#setting-default-language"),
    default_channel_style: value("#setting-default-channel-style"),
    default_target_duration_sec: integerValue(value("#setting-default-duration"), "Default duration") * 60,
    ffmpeg_path: value("#setting-ffmpeg-path"),
    ffprobe_path: value("#setting-ffprobe-path"),
    tts_provider: value("#setting-tts-provider"),
    tts_model: value("#setting-tts-model"),
    tts_voice: value("#setting-tts-voice"),
    tts_endpoint: value("#setting-tts-endpoint"),
    tts_timeout_sec: integerValue(value("#setting-tts-timeout-sec"), "TTS timeout"),
    max_asset_size_mb: integerValue(value("#setting-max-asset-size"), "Asset size limit"),
    application_port: integerValue(value("#setting-application-port"), "Application port"),
    secrets: {
      text_api_key: document.querySelector("#setting-clear-text-api-key")?.checked
        ? null
        : value("#setting-text-api-key"),
      tts_api_key: document.querySelector("#setting-clear-tts-api-key")?.checked
        ? null
        : value("#setting-tts-api-key"),
    },
    portable_secret_store_consent: Boolean(
      document.querySelector("#setting-portable-secret-consent")?.checked,
    ),
  };
  cache.operatorSettings = await request("/api/operator/settings", {
    method: "PUT",
    body: payload,
  });
  cache.providerQualification = await request(
    "/api/operator/provider-qualification",
  );
  elements.main.innerHTML = renderAppSettings(
    cache.operatorSettings,
    cache.providerQualification,
    state.settingsTab,
    cache.diagnostics,
  );
  toast(t("settings.saved_restart"), "success", 6500);
}

async function saveProjectSettings() {
  const sceneMode = value("#project-setting-scene-mode");
  cache.settings = await request(topicPath(state.topicId, "/provider-settings"), {
    method: "PUT",
    body: {
      language: value("#project-setting-language"),
      style: value("#project-setting-style"),
      tone: value("#project-setting-tone"),
      target_duration_sec: integerValue(value("#project-setting-duration"), "Target duration") * 60,
      provider: value("#project-setting-provider"),
      model: value("#project-setting-model"),
      endpoint: value("#project-setting-endpoint"),
      remote_consent: Boolean(
        document.querySelector("#project-setting-remote-consent")?.checked,
      ),
      timeout_sec: integerValue(value("#project-setting-timeout"), "Timeout"),
      retry_count: integerValue(value("#project-setting-retries"), "Retry count"),
      temperature: Number(value("#project-setting-temperature")),
      scene_mode: sceneMode,
      fixed_scene_count: sceneMode === "fixed"
        ? integerValue(value("#project-setting-fixed-scenes"), "Fixed scene count")
        : null,
      max_scenes: integerValue(value("#project-setting-max-scenes"), "Maximum scenes"),
      quality: {
        target_audience: value("#quality-target-audience"),
        style_preset: value("#quality-style-preset"),
        pacing: value("#quality-pacing"),
        words_per_minute: integerValue(value("#quality-wpm"), "Words per minute"),
        min_scene_words: integerValue(value("#quality-min-scene-words"), "Minimum scene words"),
        max_scene_words: integerValue(value("#quality-max-scene-words"), "Maximum scene words"),
        duration_tolerance_ratio: Number(value("#quality-duration-tolerance")),
        max_repeated_sentence_occurrences: integerValue(
          value("#quality-repeated-sentences"),
          "Repeated sentence limit",
        ),
        repeated_ngram_size: integerValue(value("#quality-ngram-size"), "N-gram size"),
        max_repeated_ngram_occurrences: integerValue(
          value("#quality-ngram-occurrences"),
          "Repeated n-gram limit",
        ),
        require_hook: Boolean(document.querySelector("#quality-require-hook")?.checked),
        require_transitions: Boolean(
          document.querySelector("#quality-require-transitions")?.checked,
        ),
        require_conclusion: Boolean(
          document.querySelector("#quality-require-conclusion")?.checked,
        ),
        require_cta: Boolean(document.querySelector("#quality-require-cta")?.checked),
        min_factual_claims_per_100_words: Number(value("#quality-factual-density")),
        prohibited_filler: value("#quality-prohibited-filler")
          .split("\n")
          .map((item) => item.trim())
          .filter(Boolean),
      },
      tts: projectTtsPayload(),
    },
  });
  await refreshWorkspace(false);
  setDirty(false);
  clearRecoveryBuffer();
  setSaveStatus(t("common.saved"), "saved");
  elements.main.innerHTML = renderSettings(cache.settings);
  toast(t("project_settings.saved"), "success");
}

async function refreshAudio() {
  cache.audio = await request(topicPath(state.topicId, "/audio"));
  elements.main.innerHTML = renderAudio(cache.audio, cache.audioPreview);
}

function selectedAudioScenes() {
  return Array.from(document.querySelectorAll(".audio-scene-select:checked"))
    .map((input) => input.value);
}

async function generateAudio(mode) {
  const sceneIds = mode === "missing" ? [] : selectedAudioScenes();
  if (mode !== "missing" && !sceneIds.length) {
    throw new ApiError(t("audio.error.select_scene"));
  }
  await request(topicPath(state.topicId, "/audio/generate"), {
    method: "POST",
    body: { mode, scene_ids: sceneIds },
  });
  await refreshAudio();
  toast(t("audio.toast.generated"), "success");
}

async function saveAudioProfile() {
  const profile = {
    provider: value("#audio-provider"),
    model: value("#audio-model"),
    voice: value("#audio-voice"),
    voice_name: value("#audio-voice-name"),
    language: value("#audio-language"),
    output_format: value("#audio-output-format"),
    sample_rate_hz: integerValue(value("#audio-sample-rate"), t("audio.sample_rate")),
    channels: integerValue(value("#audio-channels"), t("audio.channels")),
    speed: Number(value("#audio-speed")),
    stability: Number(value("#audio-stability")),
    similarity_boost: Number(value("#audio-similarity")),
    style: Number(value("#audio-style")),
    speaker_boost: Boolean(document.querySelector("#audio-speaker-boost")?.checked),
    normalize_loudness: Boolean(document.querySelector("#audio-normalize")?.checked),
    loudness_target_lufs: Number(value("#audio-loudness")),
    true_peak_dbfs: Number(value("#audio-true-peak")),
    trim_silence: Boolean(document.querySelector("#audio-trim")?.checked),
  };
  await request(topicPath(state.topicId, "/audio/profile"), {
    method: "PUT",
    body: { profile },
  });
  await refreshAudio();
  toast(t("audio.toast.profile_saved"), "success");
}

async function replaceSceneAudio(sceneId) {
  const input = document.querySelector(`#audio-file-${CSS.escape(sceneId)}`);
  const file = input?.files?.[0];
  if (!file) throw new ApiError(t("audio.error.choose_file"));
  await uploadAudio(state.topicId, sceneId, file);
  await refreshAudio();
  toast(t("audio.toast.imported"), "success");
}

async function approveSceneAudio(sceneId) {
  await request(topicPath(state.topicId, `/audio/scenes/${encodeURIComponent(sceneId)}/approve`), {
    method: "POST",
    body: { approved_by: "workspace" },
  });
  await refreshAudio();
  toast(t("audio.toast.approved"), "success");
}

function pronunciationRows() {
  return Array.from(document.querySelectorAll("[data-pronunciation-index]"))
    .map((row) => {
      const field = (name) => row.querySelector(`[data-pron-field='${name}']`);
      return {
        entry_id: field("entry_id").value,
        term: field("term").value,
        replacement: field("replacement").value,
        provider_alias: field("provider_alias").value || null,
        language: field("language").value,
        notes: field("notes").value,
        enabled: field("enabled").checked,
      };
    });
}

async function savePronunciation() {
  const entries = pronunciationRows();
  await request(topicPath(state.topicId, "/audio/pronunciation"), {
    method: "PUT",
    body: { entries },
  });
  await refreshAudio();
  toast(t("audio.toast.dictionary_saved"), "success");
}

function addPronunciation() {
  cache.audio.pronunciation.push({
    entry_id: `term_${Date.now()}`,
    term: "",
    replacement: "",
    provider_alias: null,
    language: cache.audio.profile.language,
    notes: "",
    enabled: true,
  });
  elements.main.innerHTML = renderAudio(cache.audio, cache.audioPreview);
}

function removePronunciation(index) {
  cache.audio.pronunciation.splice(index, 1);
  elements.main.innerHTML = renderAudio(cache.audio, cache.audioPreview);
}

async function previewPronunciation() {
  cache.audioPreview = await request(
    topicPath(state.topicId, "/audio/pronunciation/preview"),
    {
      method: "POST",
      body: { text: value("#pronunciation-preview-text") },
    },
  );
  elements.main.innerHTML = renderAudio(cache.audio, cache.audioPreview);
}

async function buildAudioManifest() {
  await request(topicPath(state.topicId, "/audio/manifest"), {
    method: "POST",
    body: {},
  });
  await refreshAudio();
  toast(t("audio.toast.manifest"), "success");
}

async function refreshVisuals() {
  cache.visuals = await request(topicPath(state.topicId, "/visuals"));
  elements.main.innerHTML = renderVisuals(
    cache.visuals,
    cache.visualPromptPreviews,
  );
}

function selectedVisualScenes() {
  return Array.from(document.querySelectorAll(".visual-scene-select:checked"))
    .map((input) => input.value);
}

async function generateVisualPrompts() {
  const sceneIds = selectedVisualScenes();
  await request(topicPath(state.topicId, "/visuals/prompts/generate"), {
    method: "POST",
    body: { scene_ids: sceneIds.length ? sceneIds : null },
  });
  await refreshVisuals();
  toast(t("visuals.toast.prompts"), "success");
}

function visualPromptPayload(sceneId) {
  const article = document.querySelector(
    `[data-visual-scene-id="${CSS.escape(sceneId)}"]`,
  );
  if (!article) throw new ApiError(t("visuals.error.editor_unavailable"));
  const field = (name) => article.querySelector(
    `[data-visual-prompt-field="${name}"]`,
  )?.value ?? "";
  const seed = field("seed").trim();
  return {
    description: field("description"),
    composition: field("composition"),
    style: field("style"),
    subject: field("subject"),
    environment: field("environment"),
    camera: field("camera"),
    lighting: field("lighting"),
    aspect_ratio: field("aspect_ratio"),
    negative_prompt: field("negative_prompt"),
    consistency_notes: field("consistency_notes"),
    channel_preset: field("channel_preset"),
    provider: field("provider"),
    model: field("model"),
    seed: seed ? integerValue(seed, t("visuals.prompt.seed")) : null,
  };
}

async function previewVisualPrompt(sceneId) {
  const result = await request(
    topicPath(
      state.topicId,
      `/visuals/scenes/${encodeURIComponent(sceneId)}/prompt/preview`,
    ),
    { method: "POST", body: { prompt: visualPromptPayload(sceneId) } },
  );
  cache.visualPromptPreviews[sceneId] = result;
  elements.main.innerHTML = renderVisuals(
    cache.visuals,
    cache.visualPromptPreviews,
  );
}

async function saveVisualPrompt(sceneId) {
  await request(
    topicPath(
      state.topicId,
      `/visuals/scenes/${encodeURIComponent(sceneId)}/prompt`,
    ),
    {
      method: "PUT",
      body: {
        prompt: visualPromptPayload(sceneId),
        updated_by: "workspace",
      },
    },
  );
  await refreshVisuals();
  toast(t("visuals.toast.prompt_saved"), "success");
}

async function generateVisuals(mode) {
  const sceneIds = mode === "missing" ? null : selectedVisualScenes();
  if (mode !== "missing" && !sceneIds.length) {
    throw new ApiError(t("visuals.error.select_scene"));
  }
  await request(topicPath(state.topicId, "/visuals/generate"), {
    method: "POST",
    body: {
      scene_ids: sceneIds,
      slot_kind: "primary",
      mode,
      provider: value("#visual-provider"),
    },
  });
  await refreshVisuals();
  toast(t("visuals.toast.generated"), "success");
}

function visualLicense(prefix) {
  return {
    licenseName: value(`#visual-license-${CSS.escape(prefix)}`),
    author: value(`#visual-author-${CSS.escape(prefix)}`),
    sourceUrl: value(`#visual-url-${CSS.escape(prefix)}`),
    notes: value(`#visual-notes-${CSS.escape(prefix)}`),
  };
}

async function importSceneVisual(sceneId, slotKind) {
  const prefix = `${sceneId}-${slotKind}`;
  const input = document.querySelector(`#visual-file-${CSS.escape(prefix)}`);
  const file = input?.files?.[0];
  if (!file) throw new ApiError(t("visuals.error.choose_file"));
  await uploadVisual(
    state.topicId,
    sceneId,
    slotKind,
    file,
    visualLicense(prefix),
  );
  await refreshVisuals();
  toast(t("visuals.toast.imported"), "success");
}

async function approveSceneVisual(sceneId, slotKind) {
  await request(
    topicPath(
      state.topicId,
      `/visuals/scenes/${encodeURIComponent(sceneId)}`
        + `/slots/${encodeURIComponent(slotKind)}/approve`,
    ),
    { method: "POST", body: { approved_by: "workspace" } },
  );
  await refreshVisuals();
  toast(t("visuals.toast.approved"), "success");
}

async function detachSceneVisual(sceneId, slotKind, approved) {
  const confirmApproved = approved && window.confirm(
    t("visuals.confirm.remove_approved"),
  );
  if (approved && !confirmApproved) return;
  await request(
    topicPath(
      state.topicId,
      `/visuals/scenes/${encodeURIComponent(sceneId)}`
        + `/slots/${encodeURIComponent(slotKind)}/detach`,
    ),
    { method: "POST", body: { confirm_approved: confirmApproved } },
  );
  await refreshVisuals();
  toast(t("visuals.toast.removed"), "success");
}

async function buildVisualManifest() {
  await request(topicPath(state.topicId, "/visuals/manifest"), {
    method: "POST",
    body: {},
  });
  await refreshVisuals();
  toast(t("visuals.toast.manifest"), "success");
}

function thumbnailSafeArea() {
  return {
    left: Number(value("#thumbnail-safe-left")),
    top: Number(value("#thumbnail-safe-top")),
    right: Number(value("#thumbnail-safe-right")),
    bottom: Number(value("#thumbnail-safe-bottom")),
  };
}

function thumbnailLicense() {
  return {
    licenseName: value("#thumbnail-license"),
    author: value("#thumbnail-author"),
    sourceUrl: value("#thumbnail-url"),
    notes: value("#thumbnail-notes"),
  };
}

async function generateThumbnail() {
  await request(topicPath(state.topicId, "/visuals/thumbnail/generate"), {
    method: "POST",
    body: {
      prompt: value("#thumbnail-prompt"),
      provider: "mock",
      title_safe_area: thumbnailSafeArea(),
    },
  });
  await refreshVisuals();
  toast(t("visuals.toast.thumbnail_generated"), "success");
}

async function importThumbnail() {
  const file = document.querySelector("#thumbnail-file")?.files?.[0];
  if (!file) throw new ApiError(t("visuals.error.choose_thumbnail"));
  await uploadThumbnail(state.topicId, file, {
    prompt: value("#thumbnail-prompt"),
    license: thumbnailLicense(),
  });
  await refreshVisuals();
  toast(t("visuals.toast.thumbnail_imported"), "success");
}

async function approveThumbnail() {
  await request(topicPath(state.topicId, "/visuals/thumbnail/approve"), {
    method: "POST",
    body: { approved_by: "workspace" },
  });
  await refreshVisuals();
  toast(t("visuals.toast.thumbnail_approved"), "success");
}

async function saveThumbnailPromiseReview() {
  const hypotheses = cache.visuals?.thumbnail_hypotheses;
  if (!hypotheses?.available) {
    throw new ApiError(t("visuals.review.unavailable"));
  }
  const selected = document.querySelector(
    'input[name="thumbnail-hypothesis"]:checked',
  )?.value;
  const checks = [...document.querySelectorAll(".thumbnail-promise-check")];
  if (!selected) throw new ApiError(t("visuals.error.select_hypothesis"));
  if (
    checks.length !== hypotheses.review_checklist.length
    || checks.some((item) => !item.checked)
  ) {
    throw new ApiError(t("visuals.error.acknowledge_checks"));
  }
  const operatorId = value("#thumbnail-review-operator");
  const notes = value("#thumbnail-review-notes");
  if (!operatorId || !notes) {
    throw new ApiError(t("visuals.error.review_identity"));
  }
  await request(
    topicPath(state.topicId, "/visuals/thumbnail/promise-review"),
    {
      method: "POST",
      body: {
        set_sha256: hypotheses.set_sha256,
        selected_hypothesis_id: selected,
        operator_id: operatorId,
        decision: value("#thumbnail-review-decision"),
        notes,
        checklist: checks.map((item) => ({
          check_id: item.dataset.checkId,
          acknowledged: true,
          note: t("visuals.review.note_template", { notes }),
        })),
      },
    },
  );
  await refreshVisuals();
  toast(t("visuals.toast.review_saved"), "success");
}

async function refreshRender() {
  cache.render = await request(topicPath(state.topicId, "/render"));
  elements.main.innerHTML = renderRender(
    cache.render,
    cache.renderLog,
    cache.renderPlan,
  );
}

function renderRequestPayload() {
  const music = document.querySelector("#render-music")?.value || "";
  return {
    profile_id: document.querySelector("#render-profile")?.value || "youtube_1080p",
    fps: Number(document.querySelector("#render-fps")?.value || 30),
    motion_preset: document.querySelector("#render-motion")?.value || "static",
    transition: document.querySelector("#render-transition")?.value || "none",
    transition_duration_sec: Number(
      document.querySelector("#render-transition-duration")?.value || 0.35,
    ),
    placeholder_mode: Boolean(document.querySelector("#render-placeholder")?.checked),
    burn_subtitles: Boolean(document.querySelector("#render-burn-subtitles")?.checked),
    embed_subtitle_track: Boolean(document.querySelector("#render-embed-subtitles")?.checked),
    background_music_asset_id: music || null,
    music_volume: Number(document.querySelector("#render-music-volume")?.value || 0.12),
    ducking_db: Number(document.querySelector("#render-ducking")?.value || -12),
    audio_fade_sec: Number(document.querySelector("#render-audio-fade")?.value || 0.5),
  };
}

async function previewRenderPlan() {
  cache.renderPlan = await request(topicPath(state.topicId, "/render/plan"), {
    method: "POST",
    body: renderRequestPayload(),
  });
  elements.main.innerHTML = renderRender(cache.render, cache.renderLog, cache.renderPlan);
  toast(t("render.plan.ready"), "success");
}

async function startRender() {
  const job = await request(topicPath(state.topicId, "/render/jobs"), {
    method: "POST",
    body: renderRequestPayload(),
  });
  cache.renderLog = null;
  cache.renderPlan = null;
  await refreshRender();
  toast(t("render.job.queued", { id: job.job_id }), "success");
}

async function cancelRenderJob(jobId) {
  await request(
    topicPath(state.topicId, `/render/jobs/${encodeURIComponent(jobId)}/cancel`),
    { method: "POST", body: {} },
  );
  await refreshRender();
  toast(t("render.job.cancel_requested"), "success");
}

async function showRenderLog(jobId) {
  cache.renderLog = await request(
    topicPath(state.topicId, `/render/jobs/${encodeURIComponent(jobId)}/log`),
  );
  elements.main.innerHTML = renderRender(cache.render, cache.renderLog, cache.renderPlan);
}

function playFinalVideo() {
  const video = document.querySelector("#final-video-preview");
  if (!video) return;
  video.scrollIntoView({ behavior: "smooth", block: "center" });
  void video.play().catch(() => toast(t("deliver.play_hint"), "warning"));
}

async function openFinalVideo(folder) {
  await request(
    topicPath(
      state.topicId,
      folder ? "/render/video/folder/open" : "/render/video/open",
    ),
    { method: "POST", body: {} },
  );
  toast(t(folder ? "deliver.folder_opened" : "deliver.file_opened"), "success");
}

function projectTtsPayload() {
  return {
    provider: value("#project-tts-provider"),
    model: value("#project-tts-model"),
    voice: value("#project-tts-voice"),
    voice_name: value("#project-tts-voice-name"),
    language: value("#project-tts-language"),
    output_format: value("#project-tts-output-format"),
    sample_rate_hz: integerValue(value("#project-tts-sample-rate"), "TTS sample rate"),
    channels: integerValue(value("#project-tts-channels"), "TTS channels"),
    final_format: value("#project-tts-final-format"),
    bitrate_kbps: integerValue(value("#project-tts-bitrate"), "TTS bitrate"),
  };
}

async function rebuildRegistry() {
  if (!window.confirm(t("recovery.rebuild.confirm"))) return;
  await request("/api/operator/recovery/action", {
    method: "POST",
    body: { action: "rebuild_registry" },
  });
  await loadProjects();
  await openGlobalView("doctor");
  toast(t("recovery.rebuild.done"), "success");
}

async function runMigration() {
  if (!window.confirm(
    t("recovery.migrate.confirm"),
  )) return;
  const result = await request("/api/operator/migrate", {
    method: "POST",
    body: { confirmation: "MIGRATE" },
  });
  await openGlobalView("doctor");
  toast(
    result.backup
      ? t("recovery.migrate.done_backup", { id: result.backup.backup_id })
      : t("recovery.migrate.done"),
    "success",
    6500,
  );
}

async function repairIssue(issueId) {
  if (!window.confirm(t("recovery.repair.confirm"))) return;
  await request("/api/operator/recovery/action", {
    method: "POST",
    body: { action: "repair", issue_id: issueId },
  });
  await loadProjects();
  await openGlobalView("doctor");
  toast(t("recovery.repair.done"), "success");
}

async function archiveIssue(issueId) {
  if (!window.confirm(t("recovery.archive.confirm"))) return;
  await request("/api/operator/recovery/action", {
    method: "POST",
    body: { action: "archive_issue", issue_id: issueId },
  });
  await loadProjects();
  await openGlobalView("doctor");
  toast(t("recovery.archive.done"), "success");
}

async function detachProject(topicId) {
  if (!window.confirm(t("recovery.detach.confirm", { id: topicId }))) return;
  await request("/api/operator/recovery/action", {
    method: "POST",
    body: { action: "detach", topic_id: topicId },
  });
  await loadProjects();
  await openGlobalView("doctor");
  toast(t("recovery.detach.done"), "success");
}

async function restoreRecoveryMove(moveId) {
  if (!window.confirm(t("recovery.restore.confirm"))) return;
  await request(`/api/operator/recovery/moves/${encodeURIComponent(moveId)}/restore`, {
    method: "POST",
    body: {},
  });
  await loadProjects();
  await openGlobalView("doctor");
  toast(t("recovery.restore.done"), "success");
}

async function createProjectBackup() {
  const topicId = value("#backup-topic-id");
  const includeExports = document.querySelector("#backup-include-exports")?.checked === true;
  const backup = await request("/api/operator/backups", {
    method: "POST",
    body: { scope: "project", topic_id: topicId, include_exports: includeExports },
  });
  cache.selectedBackup = backup;
  await renderCurrentView();
  toast(t("backups.project_created"), "success");
}

async function createAllBackup() {
  const includeExports = document.querySelector("#backup-include-exports")?.checked === true;
  const backup = await request("/api/operator/backups", {
    method: "POST",
    body: { scope: "all", include_exports: includeExports },
  });
  cache.selectedBackup = backup;
  await renderCurrentView();
  toast(t("backups.all_created"), "success");
}

async function inspectBackup(backupId) {
  cache.selectedBackup = await request(`/api/operator/backups/${encodeURIComponent(backupId)}`);
  elements.main.innerHTML = renderBackups(cache.backups, state.projects, cache.selectedBackup);
}

async function restoreBackup(backupId) {
  const sourceTopicId = value("#restore-source-topic");
  const targetTopicId = value("#restore-target-topic") || sourceTopicId;
  if (!window.confirm(t("backups.restore_confirm", { source: sourceTopicId, target: targetTopicId }))) return;
  const restored = await request(`/api/operator/backups/${encodeURIComponent(backupId)}/restore`, {
    method: "POST",
    body: { source_topic_id: sourceTopicId, target_topic_id: targetTopicId },
  });
  await loadProjects();
  await openProject(restored.topic_id);
  toast(t("backups.restored"), "success");
}

async function deleteProject(topicId) {
  await safeDeleteProject(topicId);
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
  markSaved();
  elements.main.innerHTML = renderContext(cache.context);
  await refreshWorkspace(false);
  if (!autosaving) toast(t("toast.context_saved"), "success");
}

async function refreshSources() {
  cache.sources = await request(topicPath(state.topicId, "/sources"));
  elements.main.innerHTML = renderSources(cache.sources);
}

async function addPasteSource() {
  await request(topicPath(state.topicId, "/sources/paste"), {
    method: "POST",
    body: {
      title: value("#source-new-title"),
      content: value("#source-new-content"),
      source_date: value("#source-new-date") || null,
      author: value("#source-new-author") || null,
      url: value("#source-new-url") || null,
      notes: value("#source-new-notes") || null,
      trust: value("#source-new-trust"),
      enabled: true,
    },
  });
  await refreshSources();
  toast(t("toast.source_added"), "success");
}

async function importSourceFile() {
  const file = document.querySelector("#source-import-file")?.files?.[0];
  if (!file) throw new ApiError(t("error.choose_source_file"));
  await uploadSource(state.topicId, {
    file,
    title: value("#source-import-title"),
    trust: value("#source-import-trust"),
  });
  await refreshSources();
  toast(t("toast.source_imported"), "success");
}

async function saveSource(sourceId) {
  const prefix = `#source-${CSS.escape(sourceId)}-`;
  await request(
    topicPath(state.topicId, `/sources/${encodeURIComponent(sourceId)}`),
    {
      method: "PUT",
      body: {
        title: value(`${prefix}title`),
        source_date: value(`${prefix}date`) || null,
        author: value(`${prefix}author`) || null,
        url: value(`${prefix}url`) || null,
        notes: value(`${prefix}notes`) || null,
        trust: value(`${prefix}trust`),
        enabled: Boolean(document.querySelector(`${prefix}enabled`)?.checked),
      },
    },
  );
  await refreshSources();
  toast(t("toast.source_saved"), "success");
}

async function loadPrompt() {
  const [prompt, revisions] = await Promise.all([
    request(topicPath(state.topicId, `/prompts/${state.promptStage}`)),
    request(topicPath(state.topicId, `/prompts/${state.promptStage}/revisions`)),
  ]);
  prompt.revisions = revisions.revisions;
  cache.prompt = prompt;
  elements.main.innerHTML = renderPrompts(
    cache.prompt,
    cache.promptPreview,
    state.promptMode,
    state.projectSpec,
  );
}

function changePromptMode(mode) {
  if (!guardUnsaved()) return;
  setDirty(false);
  state.promptMode = mode === "advanced" ? "advanced" : "simple";
  elements.main.innerHTML = renderPrompts(
    cache.prompt,
    cache.promptPreview,
    state.promptMode,
    state.projectSpec,
  );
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
  markSaved();
  await loadPrompt();
  await refreshWorkspace(false);
  toast(t("toast.prompt_saved"), "success");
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
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview, state.promptMode, state.projectSpec);
}

async function loadPromptHistory() {
  const payload = await request(
    topicPath(state.topicId, `/prompts/${state.promptStage}/revisions`),
  );
  cache.prompt.revisions = payload.revisions;
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview, state.promptMode, state.projectSpec);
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
  elements.main.innerHTML = renderPrompts(cache.prompt, cache.promptPreview, state.promptMode, state.projectSpec);
}

async function restorePrompt(revisionId) {
  if (!window.confirm(t("prompt.restore.confirm"))) return;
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
  toast(t("prompt.restore.done"), "success");
}

async function resetPrompt() {
  if (!window.confirm(t("prompt.reset.confirm"))) return;
  await request(topicPath(state.topicId, `/prompts/${state.promptStage}/reset`), {
    method: "POST",
    body: { expected_content_sha256: cache.prompt.active.content_sha256 },
  });
  setDirty(false);
  cache.promptPreview = null;
  await loadPrompt();
  toast(t("prompt.reset.done"), "success");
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
    throw new ApiError(t("outline.error.one_section"));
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
  await saveDraft(
    topicPath(state.topicId, "/outline/draft"),
    readOutlineEditor(), state.workspace.outline.summary,
    renderCurrentView, "outline.toast.saved",
  );
}

async function approveOutline() {
  requireSavedDraft();
  const summary = state.workspace.outline.summary;
  const result = await request(topicPath(state.topicId, "/outline/approve"), {
    method: "POST",
    body: approvalRequest(summary),
  });
  markSaved();
  await refreshWorkspace();
  toast(t("outline.toast.approved", { id: result.approved_revision_id }), "success");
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
  if (!section) throw new ApiError(t("scenes.error.approve_outline"));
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
  toast(t("scenes.toast.added"), "success");
}

async function saveScene() {
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  await saveDraft(
    topicPath(state.topicId, `/scenes/${state.sceneId}/draft`),
    readSceneEditor(), current.summary,
    refreshScenes, "scenes.toast.saved",
  );
}

async function approveScene() {
  requireSavedDraft();
  const current = state.workspace.scenes.scenes.find(
    (scene) => scene.scene_id === state.sceneId,
  );
  await request(topicPath(state.topicId, `/scenes/${state.sceneId}/approve`), {
    method: "POST",
    body: approvalRequest(current.summary),
  });
  markSaved();
  await refreshWorkspace();
  toast(t("scenes.toast.approved"), "success");
}

async function approveAllScenes() {
  requireSavedDraft();
  await request(topicPath(state.topicId, "/scenes/approve-all"), {
    method: "POST",
    body: {},
  });
  markSaved();
  await refreshWorkspace();
  toast(t("scenes.toast.all_approved"), "success");
}

async function deleteScene() {
  if (!window.confirm(t("scenes.remove.confirm", { id: state.sceneId }))) return;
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
  toast(t("scenes.remove.done"), "success");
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
    t("scenes.toast.regeneration_queued", { id: state.sceneId }),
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
    toast(t("scripts.toast.all_generated"));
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
  toast(t("scripts.toast.queued", { count: missing.length }), "success");
}

async function regenerateScript() {
  await submitGeneration(
    `/regenerate/scene-scripts/${encodeURIComponent(state.scriptSceneId)}`,
    t("scripts.toast.scene_queued", { id: state.scriptSceneId }),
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
  await saveDraft(
    topicPath(state.topicId, `/scene-scripts/${state.scriptSceneId}/draft`),
    readScriptEditor(), current.summary,
    refreshScripts, "scripts.toast.saved",
  );
}

async function approveScript() {
  requireSavedDraft();
  const current = state.workspace.scene_scripts.find(
    (script) => script.scene_id === state.scriptSceneId,
  );
  await request(
    topicPath(state.topicId, `/scene-scripts/${state.scriptSceneId}/approve`),
    { method: "POST", body: approvalRequest(current.summary) },
  );
  markSaved();
  await refreshWorkspace();
  toast(t("scripts.toast.approved"), "success");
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
  toast(t("final.toast.assembled"), "success");
}

function keepAssemblyDraft() {
  elements.assemblyDialog.close();
  state.pendingAssembly = null;
  void runAction(async () => {
    await refreshWorkspace(false);
    await refreshFinal();
    toast(t("final.toast.kept"), "success");
  });
}

async function useGeneratedAssembly() {
  elements.assemblyDialog.close();
  await restorePendingAssembly();
}

async function replaceWithGeneratedAssembly() {
  if (!window.confirm(t("final.replace.confirm"))) return;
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
  toast(t("final.replace.done"), "success");
}

async function saveFinal() {
  const text = document.querySelector("#final-editor").value;
  await saveDraft(
    topicPath(state.topicId, "/final-script/draft"),
    text, state.workspace.final_script.summary,
    refreshFinal, "final.toast.saved",
  );
}

async function approveFinal() {
  requireSavedDraft();
  await request(topicPath(state.topicId, "/final-script/approve"), {
    method: "POST",
    body: approvalRequest(state.workspace.final_script.summary),
  });
  markSaved();
  await refreshWorkspace();
  toast(t("final.toast.approved"), "success");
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
    toast(t("final.search.empty"));
    return;
  }
  editor.focus();
  editor.setSelectionRange(index, index + search.length);
}

async function submitQuality(operation) {
  const revisionId = state.workspace.final_script.summary.approved_revision_id;
  if (!revisionId) throw new ApiError(t("quality.error.approve_first"));
  const job = await request(topicPath(state.topicId, `/${operation}`), {
    method: "POST",
    body: {
      artifact_kind: "final_script",
      artifact_id: "final_script",
      revision_id: revisionId,
    },
  });
  await refreshJobs(false);
  toast(t("quality.toast.queued", { operation: localizeJobOperationName(job.operation) }), "success");
}

function localizeJobOperationName(operation) {
  const translated = t(`jobs.operation.${operation}`);
  return translated.startsWith("⟦")
    ? String(operation || "").replaceAll("_", " ")
    : translated;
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
  if (!left || !right) throw new ApiError(t("history.compare.error"));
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
  if (!window.confirm(t("history.restore.confirm"))) return;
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

async function deleteHistoryRevision(revisionId) {
  if (!window.confirm(t("history.delete.confirm"))) return;
  const target = cache.history.targetKey;
  const [kind, artifactId] = target.split("|");
  await request(
    artifactPath(kind, artifactId, `/revisions/${encodeURIComponent(revisionId)}`),
    {
      method: "DELETE",
      body: { confirmation: revisionId },
    },
  );
  await refreshWorkspace(false);
  await loadHistory(target);
  toast(t("history.delete.done"), "success");
}

async function setHistoryVisibility(revisionId, hidden) {
  const target = cache.history.targetKey;
  const [kind, artifactId] = target.split("|");
  await request(
    artifactPath(
      kind,
      artifactId,
      `/revisions/${encodeURIComponent(revisionId)}/visibility`,
    ),
    {
      method: "POST",
      body: { hidden },
    },
  );
  await loadHistory(target);
  toast(t(hidden ? "history.hide.done" : "history.show.done"), "success");
}

async function previewHistoryCleanup() {
  const preview = await request(topicPath(state.topicId, "/history/cleanup/preview"));
  cache.history = { ...cache.history, cleanupPreview: preview };
  elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

function cancelHistoryCleanup() {
  cache.history = { ...cache.history, cleanupPreview: null };
  elements.main.innerHTML = renderHistory(state.workspace, cache.history);
}

async function executeHistoryCleanup() {
  const preview = cache.history?.cleanupPreview;
  if (!preview?.unused_count || !window.confirm(t("history.cleanup.dialog"))) return;
  const target = cache.history.targetKey;
  const result = await request(topicPath(state.topicId, "/history/cleanup"), {
    method: "POST",
    body: {
      expected_fingerprint: preview.fingerprint,
      confirmation: "DELETE_UNUSED_REVISIONS",
    },
  });
  await refreshWorkspace(false);
  await loadHistory(target);
  toast(t("history.cleanup.done", { count: result.deleted_count }), "success");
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
  toast(t("jobs.cancel_requested"), "success");
}

async function refreshExport() {
  const [readiness, assets, exports, rendering] = await Promise.all([
    request(topicPath(state.topicId, "/export/readiness")),
    request(topicPath(state.topicId, "/assets")),
    request(topicPath(state.topicId, "/exports")),
    request(topicPath(state.topicId, "/render")),
  ]);
  cache.export = {
    readiness,
    assets,
    exports,
    rendering,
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
  if (!file) throw new ApiError(t("deliver.error.choose_asset"));
  if (["scene_image", "scene_audio"].includes(kind) && !sceneId) {
    throw new ApiError(t("deliver.error.choose_scene"));
  }
  await uploadAsset(state.topicId, { kind, sceneId, file });
  setDirty(false);
  await refreshExport();
  toast(t("deliver.toast.asset_imported"), "success");
}

async function deleteAsset(assetId) {
  if (!window.confirm(t("deliver.confirm.delete_asset"))) return;
  await request(topicPath(state.topicId, `/assets/${assetId}`), {
    method: "DELETE",
    body: {},
  });
  await refreshExport();
  toast(t("deliver.toast.asset_deleted"), "success");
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
  toast(t("deliver.toast.metadata_saved"), "success");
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
  toast(t("deliver.toast.music_saved"), "success");
}

async function createExport() {
  const body = {};
  const readiness = cache.export.readiness;
  if (readiness.status === "READY_WITH_WARNINGS") {
    const warningBlockers = (readiness.blockers || []).filter(
      (item) => item.severity === "warning",
    );
    const operatorId = document.querySelector("#export-override-operator")?.value.trim();
    const reason = document.querySelector("#export-override-reason")?.value.trim();
    if (!operatorId || !reason) {
      throw new ApiError(t("deliver.error.warning_identity"));
    }
    const revisionId = warningBlockers[0]?.revision_id;
    if (!revisionId) {
      throw new ApiError(t("deliver.error.warning_revision"));
    }
    body.quality_override = {
      schema_version: 1,
      reason,
      operator_id: operatorId,
      created_at: new Date().toISOString(),
      blocker_codes: warningBlockers.map((item) => item.code),
      revision_id: revisionId,
      scope: "single_export",
    };
  }
  const result = await request(topicPath(state.topicId, "/exports"), {
    method: "POST",
    body,
  });
  await refreshExport();
  cache.export.selectedExport = result;
  elements.main.innerHTML = renderExport(cache.export, state.workspace.scenes);
  toast(t("deliver.toast.package_created"), "success");
}

async function showExport(exportId) {
  cache.export.selectedExport = await request(
    topicPath(state.topicId, `/exports/${encodeURIComponent(exportId)}`),
  );
  elements.main.innerHTML = renderExport(cache.export, state.workspace.scenes);
}

async function refreshWorkspace(render = true) {
  if (!state.topicId) return;
  const topicId = state.topicId;
  const production = await request(topicPath(topicId, "/production"));
  if (state.topicId !== topicId) return;
  applyProductionSnapshot(production);
  renderChrome();
  if (render) await renderCurrentView();
}

async function saveEditorialReview() {
  const summary = state.workspace.content_quality_summary;
  if (!summary?.available || summary.stale) {
    throw new ApiError(t("quality.review.error.analysis"));
  }
  const dimensions = summary.editorial_rubric?.dimensions || [];
  const checks = [...document.querySelectorAll(".editorial-check")];
  if (checks.length !== dimensions.length || checks.some((item) => !item.checked)) {
    throw new ApiError(t("quality.review.error.checks"));
  }
  const operatorId = document.querySelector("#editorial-review-operator").value.trim();
  const notes = document.querySelector("#editorial-review-notes").value.trim();
  if (!operatorId || !notes) {
    throw new ApiError(t("quality.review.error.identity"));
  }
  await request(topicPath(state.topicId, "/editorial-review"), {
    method: "POST",
    body: {
      revision_id: summary.revision_id,
      content_sha256: summary.content_sha256,
      operator_id: operatorId,
      decision: document.querySelector("#editorial-review-decision").value,
      notes,
      checklist: checks.map((item) => ({
        dimension_id: item.dataset.dimensionId,
        acknowledged: true,
        note: t("quality.review.note_template", { notes }),
      })),
    },
  });
  await refreshWorkspace(false);
  elements.main.innerHTML = renderQuality(state.workspace);
  toast(t("quality.review.saved"), "success");
}

async function refreshJobs(render = true) {
  if (!state.topicId) return;
  const payload = await request(`/api/jobs?topic_id=${encodeURIComponent(state.topicId)}`);
  state.jobs = payload.jobs;
  if (payload.workflow) state.workflow = payload.workflow;
  renderChrome();
  if (render && state.view === "jobs") {
    elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
  }
}

async function pollJobs() {
  if (polling || !state.topicId || !claimJobPollLease()) return;
  polling = true;
  try {
    const payload = await request(`/api/jobs?topic_id=${encodeURIComponent(state.topicId)}`);
    const jobsChanged = JSON.stringify(payload.jobs) !== JSON.stringify(state.jobs);
    const newTerminal = payload.jobs.filter(
      (job) => isTerminalJob(job) && !state.lastTerminalJobIds.has(job.job_id),
    );
    state.jobs = payload.jobs;
    if (payload.workflow) state.workflow = payload.workflow;
    for (const job of payload.jobs.filter(isTerminalJob)) {
      state.lastTerminalJobIds.add(job.job_id);
    }
    setConnection(true);
    if (jobsChanged) renderChrome();
    if (state.view === "jobs" && !state.dirty) {
      elements.main.innerHTML = renderJobs(state.jobs, cache.jobLog);
    }
    if (newTerminal.length && !state.dirty && state.view !== "jobs") {
      await refreshWorkspace(false);
      await renderCurrentView();
      const failed = newTerminal.filter((job) => job.status === "FAILED");
      toast(
        failed.length
          ? t("jobs.failed_count", { count: failed.length })
          : t("jobs.generation_completed"),
        failed.length ? "error" : "success",
      );
    }
    if (
      state.view === "render"
      && !state.dirty
      && (cache.render?.jobs || []).some((job) =>
        ["queued", "running", "cancelling"].includes(job.status)
      )
    ) {
      await refreshRender();
    }
    pollFailureCount = 0;
  } catch (error) {
    pollFailureCount += 1;
    if (error instanceof ApiError && error.code === "NETWORK_ERROR") {
      setConnection(false);
    }
  } finally {
    polling = false;
  }
}

async function saveDraft(path, content, summary, render, message) {
  cancelAutosave();
  const key = recoveryStorageKey();
  const target = currentRecoveryTarget();
  const fields = JSON.stringify(serializeDirtyFields());
  const isCurrent = () => key === recoveryStorageKey() && target === currentRecoveryTarget();
  draftSaveInProgress = true;
  setSaveStatus(t("save.saving"), "saving");
  try {
    await saveDraftAndRefresh(
      elements.main,
      () => request(path, {
        method: "PUT",
        body: {
          content,
          expected_content_sha256: summary.content_sha256 || "0".repeat(64),
          editor_state: { source: "browser" },
        },
      }),
      async () => {
        if (!isCurrent()) return;
        await refreshWorkspace(false);
        if (!isCurrent()) return;
        if (fields !== JSON.stringify(serializeDirtyFields())) {
          // Keep edits made during the request and retry against the updated draft.
          persistRecoveryBuffer();
          scheduleAutosave();
          return;
        }
        markSaved();
        await render();
        if (!autosaving) toast(t(message), "success");
      },
    );
  } catch (error) {
    if (isCurrent()) setSaveStatus(t("save.unsaved"), "unsaved");
    throw error;
  } finally {
    draftSaveInProgress = false;
  }
}

function requireSavedDraft() {
  if (state.dirty || autosaving || draftSaveInProgress) {
    throw new ApiError(t("error.save_before_approval"));
  }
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
  if (type === "integer") return integerValue(value, t("error.prompt_variable"));
  if (type === "number") {
    const number = Number(value);
    if (!Number.isFinite(number)) throw new ApiError(t("error.prompt_number"));
    return number;
  }
  if (type === "boolean") return ["true", "1", "yes"].includes(value.toLowerCase());
  if (type === "object" || type === "array") {
    try {
      return JSON.parse(value);
    } catch {
      throw new ApiError(t("error.prompt_json"));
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
    throw new ApiError(t("error.valid_json_object", { label, error: error.message }));
  }
}

function integerValue(value, label) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 0) {
    throw new ApiError(t("error.non_negative_integer", { label }));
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

function value(selector) {
  return document.querySelector(selector)?.value?.trim() || "";
}

function autosaveHandler() {
  return {
    context: saveContext,
    outline: saveOutline,
    scenes: saveScene,
    scripts: saveScript,
    final: saveFinal,
  }[state.view] || null;
}

function scheduleAutosave() {
  cancelAutosave();
  if (!autosaveHandler()) return;
  autosaveTimer = window.setTimeout(() => void runAutosave(), 1800);
}

function cancelAutosave() {
  if (autosaveTimer !== null) window.clearTimeout(autosaveTimer);
  autosaveTimer = null;
}

async function runAutosave() {
  autosaveTimer = null;
  const handler = autosaveHandler();
  if (!handler || !state.dirty || autosaving || draftSaveInProgress) return;
  autosaving = true;
  setSaveStatus(t("save.saving"), "saving");
  try {
    for (let attempt = 1; attempt <= 3; attempt += 1) {
      try {
        await handler();
        if (!state.dirty) setSaveStatus(t("common.saved"), "saved");
        return;
      } catch (error) {
        const transient = error instanceof ApiError
          && (error.code === "NETWORK_ERROR" || error.status >= 500);
        if (!transient || attempt === 3) throw error;
        setSaveStatus(t("save.retry", { attempt, total: 2 }), "retrying");
        await new Promise((resolve) => window.setTimeout(resolve, attempt * 500));
      }
    }
  } catch (error) {
    setSaveStatus(t("save.unsaved"), "unsaved");
    if (error instanceof ApiError && error.status === 409) {
      await refreshConflictBase();
      showRecoveryConflict(error.message);
    } else {
      toast(t("save.failed", { error: errorMessage(error) }), "error", 6500);
    }
  } finally {
    autosaving = false;
  }
}

function applyProductionSnapshot(snapshot) {
  if (!snapshot?.workspace || !snapshot?.workflow || !Array.isArray(snapshot.jobs)) {
    throw new ApiError(t("error.snapshot_incomplete"), {
      code: "MALFORMED_RESPONSE",
    });
  }
  state.workspace = {
    ...snapshot.workspace,
    render: snapshot.render || null,
    exports: snapshot.exports || { exports: [] },
    exportReadiness: snapshot.export_readiness || null,
  };
  state.workflow = snapshot.workflow;
  state.projectSpec = snapshot.effective_project_spec || null;
  state.jobs = snapshot.jobs;
}

function scheduleJobPoll(delay = nextJobPollDelay()) {
  if (pollTimer !== null) window.clearTimeout(pollTimer);
  pollTimer = window.setTimeout(async () => {
    pollTimer = null;
    await pollJobs();
    scheduleJobPoll();
  }, Math.max(0, delay));
}

function nextJobPollDelay() {
  if (document.hidden) return JOB_POLL_DELAYS_MS.HIDDEN;
  const activeGeneration = state.jobs.some((job) => !isTerminalJob(job));
  const activeRender = (cache.render?.jobs || []).some((job) =>
    ["queued", "running", "cancelling"].includes(job.status)
  );
  const base = activeGeneration || activeRender
    ? JOB_POLL_DELAYS_MS.ACTIVE
    : JOB_POLL_DELAYS_MS.IDLE;
  return Math.min(
    JOB_POLL_DELAYS_MS.MAX_BACKOFF,
    base * (2 ** Math.min(pollFailureCount, 6)),
  );
}

function jobPollLeaseKey() {
  return state.topicId ? `${JOB_POLL_LEASE_PREFIX}${state.topicId}` : null;
}

function claimJobPollLease() {
  const key = jobPollLeaseKey();
  if (!key || document.hidden) return false;
  try {
    const now = Date.now();
    const current = JSON.parse(window.localStorage.getItem(key) || "null");
    if (
      current
      && current.owner !== JOB_POLL_OWNER_ID
      && Number(current.expires_at) > now
    ) {
      return false;
    }
    window.localStorage.setItem(
      key,
      JSON.stringify({
        owner: JOB_POLL_OWNER_ID,
        expires_at: now + JOB_POLL_LEASE_MS,
      }),
    );
    const claimed = JSON.parse(window.localStorage.getItem(key) || "null");
    return claimed?.owner === JOB_POLL_OWNER_ID;
  } catch (_error) {
    return true;
  }
}

function releaseJobPollLease() {
  const key = jobPollLeaseKey();
  if (!key) return;
  try {
    const current = JSON.parse(window.localStorage.getItem(key) || "null");
    if (current?.owner === JOB_POLL_OWNER_ID) {
      window.localStorage.removeItem(key);
    }
  } catch (_error) {
    // A blocked storage API falls back to independent bounded polling.
  }
}

function markSaved() {
  setDirty(false);
  cancelAutosave();
  clearRecoveryBuffer();
  setSaveStatus(t("common.saved"), "saved");
}

function setSaveStatus(text, status) {
  elements.saveStatus.textContent = text;
  elements.saveStatus.className = `save-status ${status}`;
}

function recoveryStorageKey() {
  if (!state.topicId || !autosaveHandler()) return null;
  return `toyougen.recovery.${state.topicId}.${state.view}`;
}

function currentRecoveryTarget() {
  if (state.view === "scenes") return state.sceneId;
  if (state.view === "scripts") return state.scriptSceneId;
  return state.view;
}

function currentBaseHash() {
  if (state.view === "context") return cache.context?.content_sha256 || null;
  if (state.view === "outline") return state.workspace?.outline?.summary?.content_sha256 || null;
  if (state.view === "scenes") {
    return state.workspace?.scenes?.scenes
      ?.find((item) => item.scene_id === state.sceneId)?.summary?.content_sha256 || null;
  }
  if (state.view === "scripts") {
    return state.workspace?.scene_scripts
      ?.find((item) => item.scene_id === state.scriptSceneId)?.summary?.content_sha256 || null;
  }
  if (state.view === "final") return state.workspace?.final_script?.summary?.content_sha256 || null;
  return null;
}

function serializeDirtyFields() {
  return Array.from(document.querySelectorAll("[data-dirty='true']")).map((field) => ({
    tag: field.tagName,
    type: field.type || "",
    value: field.value,
    checked: field.checked === true,
  }));
}

function persistRecoveryBuffer() {
  const key = recoveryStorageKey();
  const fields = serializeDirtyFields();
  if (!key || !fields.length) return;
  localStorage.setItem(key, JSON.stringify({
    schema_version: 1,
    topic_id: state.topicId,
    view: state.view,
    target_id: currentRecoveryTarget(),
    base_content_sha256: currentBaseHash(),
    saved_at: new Date().toISOString(),
    fields,
  }));
}

function readRecoveryBuffer() {
  const key = recoveryStorageKey();
  if (!key) return null;
  try {
    const value = JSON.parse(localStorage.getItem(key) || "null");
    return value?.schema_version === 1 ? value : null;
  } catch {
    localStorage.removeItem(key);
    return null;
  }
}

function clearRecoveryBuffer() {
  const key = recoveryStorageKey();
  if (key) localStorage.removeItem(key);
  pendingRecoveryBuffer = null;
}

function restoreRecoveryBuffer() {
  const buffer = readRecoveryBuffer();
  if (!buffer?.fields?.length) return;
  if (buffer.target_id !== currentRecoveryTarget()) {
    if (state.view === "scenes" && state.workspace.scenes.scenes.some((item) => item.scene_id === buffer.target_id)) {
      state.sceneId = buffer.target_id;
      elements.main.innerHTML = renderScenes(
        state.workspace.scenes,
        state.sceneId,
        state.workspace.outline,
      );
    } else if (state.view === "scripts" && state.workspace.scenes.scenes.some((item) => item.scene_id === buffer.target_id)) {
      state.scriptSceneId = buffer.target_id;
      elements.main.innerHTML = renderScripts(
        state.workspace.scenes,
        state.workspace.scene_scripts,
        state.scriptSceneId,
        cache.scriptRevisions,
      );
    }
  }
  if (buffer.base_content_sha256 !== currentBaseHash()) {
    pendingRecoveryBuffer = buffer;
    showRecoveryConflict(t("recovery_buffer.server_changed"));
    return;
  }
  if (applyRecoveryBuffer(buffer)) {
    setDirty(true);
    setSaveStatus(t("save.recovered"), "recovered");
    scheduleAutosave();
    toast(t("recovery_buffer.recovered"), "success", 6500);
  }
}

function applyRecoveryBuffer(buffer) {
  const fields = Array.from(document.querySelectorAll("[data-dirty='true']"));
  if (fields.length !== buffer.fields.length) return false;
  fields.forEach((field, index) => {
    field.value = buffer.fields[index].value;
    if (["checkbox", "radio"].includes(field.type)) {
      field.checked = buffer.fields[index].checked;
    }
    field.dispatchEvent(new Event("change", { bubbles: true }));
  });
  return true;
}

function showRecoveryConflict(message) {
  pendingRecoveryBuffer = pendingRecoveryBuffer || readRecoveryBuffer();
  elements.recoveryMessage.textContent = `${message} ${t("recovery_buffer.choose")}`;
  if (!elements.recoveryDialog.open) elements.recoveryDialog.showModal();
}

async function refreshConflictBase() {
  if (!state.topicId) return;
  if (state.view === "context") {
    cache.context = await request(topicPath(state.topicId, "/context"));
  } else if (state.view === "outline") {
    state.workspace.outline = await request(topicPath(state.topicId, "/outline"));
  } else if (state.view === "scenes") {
    state.workspace.scenes = await request(topicPath(state.topicId, "/scenes"));
  } else if (state.view === "scripts") {
    const scenes = await request(topicPath(state.topicId, "/scenes"));
    state.workspace.scenes = scenes;
    state.workspace.scene_scripts = await Promise.all(
      scenes.scenes.map((scene) => request(
        topicPath(state.topicId, `/scene-scripts/${scene.scene_id}`),
      )),
    );
  } else if (state.view === "final") {
    state.workspace.final_script = await request(
      topicPath(state.topicId, "/final-script"),
    );
  }
}

function restorePendingRecoveryBuffer() {
  if (!pendingRecoveryBuffer || !applyRecoveryBuffer(pendingRecoveryBuffer)) {
    toast(t("recovery_buffer.mismatch"), "error");
    return;
  }
  pendingRecoveryBuffer.base_content_sha256 = currentBaseHash();
  setDirty(true);
  persistRecoveryBuffer();
  setSaveStatus(t("save.unsaved"), "unsaved");
  elements.recoveryDialog.close();
  scheduleAutosave();
}

async function discardPendingRecoveryBuffer() {
  clearRecoveryBuffer();
  elements.recoveryDialog.close();
  setDirty(false);
  setSaveStatus(t("common.saved"), "saved");
  await renderCurrentView();
}

function setConnection(connected) {
  elements.connection.textContent = connected ? t("header.local") : t("header.offline");
  elements.connection.classList.toggle("offline", !connected);
}

async function runAction(callback, button = null) {
  const wasDisabled = button?.disabled === true;
  if (button) {
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
  }
  try {
    await callback();
    setConnection(true);
  } catch (error) {
    if (error instanceof ApiError && error.code === "NETWORK_ERROR") {
      setConnection(false);
    }
    if (error instanceof ApiError && error.status === 409) {
      await refreshConflictBase();
      showRecoveryConflict(error.message);
    }
    toast(errorMessage(error), "error", 6500);
  } finally {
    if (button && button.isConnected) {
      button.disabled = wasDisabled;
      button.removeAttribute("aria-busy");
    }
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
