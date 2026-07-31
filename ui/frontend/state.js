export const NAV_ITEMS = [
  ["context", "Context"],
  ["sources", "Sources"],
  ["prompts", "Prompts"],
  ["outline", "Outline"],
  ["scenes", "Scenes"],
  ["scripts", "Scene Scripts"],
  ["final", "Final Script"],
  ["quality", "Quality"],
  ["audio", "Audio"],
  ["visuals", "Visuals"],
  ["render", "Render"],
  ["history", "History"],
  ["jobs", "Jobs"],
  ["export", "Export"],
  ["settings", "Settings"],
];

export const state = {
  projects: [],
  topicId: null,
  workspace: null,
  view: "projects",
  jobs: [],
  dirty: false,
  loading: false,
  promptStage: "outline",
  sceneId: null,
  scriptSceneId: null,
  outlineMode: "structured",
  historyTarget: null,
  pendingAssembly: null,
  lastTerminalJobIds: new Set(),
  registryError: null,
  projectSearch: "",
  projectStatusFilter: "active",
};

export const GLOBAL_VIEWS = new Set([
  "projects",
  "doctor",
  "backups",
  "app_settings",
]);

export function setDirty(value) {
  state.dirty = Boolean(value);
  document.body.classList.toggle("has-unsaved-changes", state.dirty);
}

export function guardUnsaved() {
  if (!state.dirty) return true;
  return window.confirm("Discard unsaved changes?");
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

export function navStatus(key, workspace, jobs) {
  if (!workspace) return "NOT_GENERATED";
  if (key === "context") {
    return workspace.context_summary.available ? "APPROVED" : "NOT_GENERATED";
  }
  if (key === "sources") return "GENERATED";
  if (key === "prompts" || key === "settings") return "APPROVED";
  if (key === "outline") return artifactStatus(workspace.outline.summary);
  if (key === "scenes") return artifactStatus(workspace.scenes.scene_plan_summary);
  if (key === "scripts") {
    const scripts = workspace.scene_scripts;
    if (!scripts.length) return "NOT_GENERATED";
    if (scripts.some((item) => artifactStatus(item.summary) === "STALE")) return "STALE";
    if (scripts.some((item) => artifactStatus(item.summary) === "DRAFT")) return "DRAFT";
    if (scripts.every((item) => item.summary.approved_revision_id)) return "APPROVED";
    if (scripts.some((item) => item.summary.available)) return "GENERATED";
    return "NOT_GENERATED";
  }
  if (key === "final") return artifactStatus(workspace.final_script.summary);
  if (key === "quality") {
    const content = workspace.content_quality_summary;
    if (content?.available) {
      if (content.stale) return "STALE";
      if (content.status === "blocked") return "INVALID";
      if (content.status === "warning") return "WARNING";
    }
    const validation = workspace.validation_summary;
    if (!validation.available) return "NOT_GENERATED";
    if (validation.stale) return "STALE";
    return validation.valid ? "APPROVED" : "INVALID";
  }
  if (["audio", "visuals", "render"].includes(key)) return "GENERATED";
  if (key === "jobs") {
    if (jobs.some((job) => ["QUEUED", "RUNNING", "CANCEL_REQUESTED"].includes(job.status))) {
      return "RUNNING";
    }
    if (jobs.some((job) => job.status === "FAILED")) return "FAILED";
    return jobs.length ? "APPROVED" : "NOT_GENERATED";
  }
  if (key === "history" || key === "export") return "GENERATED";
  return "NOT_GENERATED";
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
