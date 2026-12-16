// Guide operators through their first project and resume saved progress.
import { t } from "./i18n.js";

const STORAGE_KEY = "toyougen.firstVideoGuide.v1";

export const FIRST_VIDEO_STEPS = Object.freeze([
  { key: "project", view: "overview", needsProject: false },
  { key: "research", view: "sources", needsProject: true },
  { key: "plan", view: "prompts", needsProject: true },
  { key: "script", view: "final", needsProject: true },
  { key: "audio", view: "audio", needsProject: true },
  { key: "visuals", view: "visuals", needsProject: true },
  { key: "render", view: "render", needsProject: true },
  { key: "deliver", view: "export", needsProject: true },
]);

export function readTutorialProgress() {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    return {
      step: Math.min(Math.max(Number(stored.step) || 0, 0), FIRST_VIDEO_STEPS.length - 1),
      completed: Boolean(stored.completed),
      skipped: Boolean(stored.skipped),
    };
  } catch {
    return { step: 0, completed: false, skipped: false };
  }
}

export function writeTutorialProgress(progress) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify({
    step: Math.min(Math.max(Number(progress.step) || 0, 0), FIRST_VIDEO_STEPS.length - 1),
    completed: Boolean(progress.completed),
    skipped: Boolean(progress.skipped),
  }));
}

export function restartTutorial() {
  const progress = { step: 0, completed: false, skipped: false };
  writeTutorialProgress(progress);
  return progress;
}

export function renderFirstVideoGuide(progress, hasProject) {
  const current = FIRST_VIDEO_STEPS[progress.step] || FIRST_VIDEO_STEPS[0];
  const number = progress.step + 1;
  const percent = Math.round((number / FIRST_VIDEO_STEPS.length) * 100);
  const projectBlocked = current.needsProject && !hasProject;
  return `
    <div class="tutorial-shell">
      <header class="tutorial-header">
        <div>
          <span class="eyebrow">${escapeHtml(t("tutorial.eyebrow"))}</span>
          <h2 id="tutorial-title">${escapeHtml(t("tutorial.title"))}</h2>
        </div>
        <button class="icon-button" type="button" data-action="tutorial-close" aria-label="${escapeHtml(t("common.close"))}">&times;</button>
      </header>
      <div class="tutorial-progress-row">
        <span>${escapeHtml(t("tutorial.step", { current: number, total: FIRST_VIDEO_STEPS.length }))}</span>
        <strong>${percent}%</strong>
      </div>
      <div class="progress-track" role="progressbar" aria-valuemin="1" aria-valuemax="${FIRST_VIDEO_STEPS.length}" aria-valuenow="${number}">
        <span style="width:${percent}%"></span>
      </div>
      <ol class="tutorial-dots" aria-label="${escapeHtml(t("tutorial.progress"))}">
        ${FIRST_VIDEO_STEPS.map((step, index) => `<li class="${index < progress.step ? "done" : index === progress.step ? "active" : ""}" aria-current="${index === progress.step ? "step" : "false"}">${index + 1}</li>`).join("")}
      </ol>
      <section class="tutorial-step-card">
        <div class="tutorial-step-number" aria-hidden="true">${String(number).padStart(2, "0")}</div>
        <div>
          <h3>${escapeHtml(t(`tutorial.${current.key}.title`))}</h3>
          <dl class="tutorial-step-details">
            <div><dt>${escapeHtml(t("tutorial.what"))}</dt><dd>${escapeHtml(t(`tutorial.${current.key}.body`))}</dd></div>
            <div><dt>${escapeHtml(t("tutorial.why"))}</dt><dd>${escapeHtml(t(`tutorial.${current.key}.why`))}</dd></div>
            <div><dt>${escapeHtml(t("tutorial.expected"))}</dt><dd>${escapeHtml(t(`tutorial.${current.key}.expected`))}</dd></div>
            <div><dt>${escapeHtml(t("tutorial.trouble"))}</dt><dd>${escapeHtml(t(`tutorial.${current.key}.trouble`))}</dd></div>
          </dl>
          ${projectBlocked ? `<div class="info-banner">${escapeHtml(t("tutorial.project_required"))}</div>` : ""}
        </div>
      </section>
      <footer class="tutorial-actions">
        <button type="button" data-action="tutorial-skip">${escapeHtml(t("tutorial.skip"))}</button>
        <div class="inline-actions">
          <button type="button" data-action="tutorial-previous" ${progress.step === 0 ? "disabled" : ""}>${escapeHtml(t("common.back"))}</button>
          <button type="button" data-action="tutorial-go" data-view="${current.view}" data-needs-project="${current.needsProject}">${escapeHtml(t(projectBlocked ? "tutorial.create_project" : "tutorial.open_step"))}</button>
          <button class="primary" type="button" data-action="tutorial-next">${escapeHtml(t(progress.step === FIRST_VIDEO_STEPS.length - 1 ? "tutorial.finish" : "common.next"))}</button>
        </div>
      </footer>
      ${(progress.completed || progress.skipped) ? `<button class="tutorial-restart" type="button" data-action="tutorial-restart">${escapeHtml(t("tutorial.restart"))}</button>` : ""}
    </div>`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
