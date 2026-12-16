// Keep browser selections and workflow state consistent across views.
import { t } from "./i18n.js";

export const VIEW_LABELS = {
  overview: "Overview",
  context: "Context",
  sources: "Sources",
  prompts: "Prompts",
  outline: "Outline",
  scenes: "Scenes",
  scripts: "Scene Scripts",
  final: "Final Script",
  quality: "Quality",
  audio: "Audio",
  visuals: "Visuals",
  render: "Render",
  repurpose: "Repurpose Studio",
  history: "History",
  jobs: "Jobs",
  export: "Export",
  settings: "Settings",
};

export const state = {
  projects: [],
  demoTopicId: null,
  topicId: null,
  workspace: null,
  workflow: null,
  projectSpec: null,
  view: "projects",
  jobs: [],
  dirty: false,
  loading: false,
  promptStage: "outline",
  promptMode: "simple",
  sceneId: null,
  scriptSceneId: null,
  outlineMode: "structured",
  historyTarget: null,
  pendingAssembly: null,
  lastTerminalJobIds: new Set(),
  registryError: null,
  projectSearch: "",
  projectStatusFilter: "active",
  settingsTab: "basic",
};

export const GLOBAL_VIEWS = new Set([
  "projects",
  "help",
  "doctor",
  "backups",
  "app_settings",
]);

export function setDirty(value) {
  state.dirty = Boolean(value);
  document.body.classList.toggle("has-unsaved-changes", state.dirty);
}

// The write response arrives before the workspace exposes the new approval hash.
export async function saveDraftAndRefresh(editor, write, refresh) {
  const actions = editor.querySelectorAll(
    'button[data-action^="approve-"]:enabled, button[data-action^="save-"]:enabled',
  );
  for (const button of actions) button.disabled = true;
  try {
    await write();
    await refresh();
  } finally {
    for (const button of actions) {
      if (button.isConnected) button.disabled = false;
    }
  }
}

export function guardUnsaved() {
  if (!state.dirty) return true;
  return window.confirm(t("error.unsaved"));
}

export function rememberWorkspace() {
  if (state.topicId) localStorage.setItem("toyougen.topic", state.topicId);
  else localStorage.removeItem("toyougen.topic");
  localStorage.setItem("toyougen.view", state.view);
}

export function restoreWorkspaceChoice() {
  return {
    topicId: localStorage.getItem("toyougen.topic"),
    view: localStorage.getItem("toyougen.view") || "context",
  };
}

export function artifactStatus(summary) {
  if (!summary) return "NOT_GENERATED";
  if (summary.approval_stale || summary.draft_stale) return "STALE";
  if (
    summary.approved_revision_id
    && summary.draft_content_sha256
    && summary.draft_content_sha256 === summary.approved_content_sha256
  ) return "APPROVED";
  if (summary.draft_exists) return "DRAFT";
  if (summary.approved_revision_id) return "APPROVED";
  if (summary.available) return "GENERATED";
  return "NOT_GENERATED";
}

export function workflowStageForView(workflow, view) {
  return workflow?.stages?.find((stage) => stage.views.includes(view)) || null;
}

export function navStatus(stage) {
  return stage?.state || "FAILED";
}

export function countText(value) {
  const text = String(value || "");
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  return {
    characters: text.length,
    words,
    durationSec: Math.round((words / 150) * 60),
  };
}

export function statusClass(value) {
  return String(value || "")
    .toLowerCase()
    .replaceAll(" ", "_")
    .replace(/[^a-z0-9_-]/g, "_");
}
