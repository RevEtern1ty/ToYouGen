// Render project screens and review controls from current workspace data.
import {
  VIEW_LABELS,
  artifactStatus,
  countText,
  navStatus,
  statusClass,
  workflowStageForView,
} from "./state.js";
import {
  formatLocalizedDate,
  t,
  translateStatus,
} from "./i18n.js";
import { HELP_SECTIONS } from "./help-content.js";
import { renderFieldHelp } from "./field-help.js";

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function renderProjectRail(projects, topicId) {
  if (!projects.length) {
    return `<div class="empty-state compact-empty">${escapeHtml(t("empty.projects.title"))}</div>`;
  }
  return projects
    .map(
      (project) => `
        <button class="project-item ${project.topic_id === topicId ? "active" : ""}"
                type="button"
                data-action="open-project"
                data-topic-id="${escapeHtml(project.topic_id)}"
                ${project.error ? "disabled" : ""}>
          <strong>${escapeHtml(project.title)}</strong>
          <span>${escapeHtml(t("projects.card.stage"))}: ${escapeHtml(viewLabel(project.current_stage))}</span>
        </button>`,
    )
    .join("");
}

export function renderNavigation(view, workspace, workflow) {
  if (!workspace) return "";
  const stages = workflow?.stages || [];
  if (!stages.length) {
    return `<div class="nav-error" role="status">${escapeHtml(t("error.generic"))}</div>`;
  }
  const currentStage = workflowStageForView(workflow, view) || stages[0];
  return `
    <div class="nav-heading">${escapeHtml(t("workflow.title"))}</div>
    <div class="workflow-stages" aria-label="${escapeHtml(t("workflow.title"))}">
    ${stages.map((stage, index) => {
      const status = navStatus(stage);
      const active = view !== "repurpose" && currentStage.key === stage.key;
      const label = escapeHtml(t(`workflow.${stage.key}.title`));
      const statusLabel = escapeHtml(translateStatus(status));
      return `
        <section class="workflow-stage ${active ? "active" : ""}">
        <button class="stage-button ${active ? "active" : ""}"
                type="button"
                data-action="navigate"
                data-view="${escapeHtml(stage.primary_view)}"
                aria-current="${active ? "step" : "false"}"
                aria-label="Stage ${index + 1}: ${label}, ${statusLabel}">
          <span class="stage-index" aria-hidden="true">${index + 1}</span>
          <span class="stage-label">${label}</span>
          <span class="stage-status">
            <span class="nav-dot ${statusClass(status)}" aria-hidden="true"></span>
            <span>${statusLabel}</span>
          </span>
        </button>
        ${active ? `
          <div class="stage-views" aria-label="${label} screens">
            ${stage.views.map((key) => `
              <button class="stage-view ${view === key ? "active" : ""}"
                      type="button"
                      data-action="navigate"
                      data-view="${escapeHtml(key)}"
                      ${view === key ? 'aria-current="page"' : ""}>
                ${escapeHtml(viewLabel(key))}
              </button>`).join("")}
          </div>` : ""}
        </section>`;
    }).join("")}
    </div>
    <div class="nav-heading postproduction-heading">${escapeHtml(t("repurpose.nav.group"))}</div>
    <button class="stage-button repurpose-nav ${view === "repurpose" ? "active" : ""}"
            type="button" data-action="navigate" data-view="repurpose"
            ${view === "repurpose" ? 'aria-current="page"' : ""}>
      <span class="stage-index" aria-hidden="true">+</span>
      <span class="stage-label">${escapeHtml(t("repurpose.title"))}</span>
      <span class="stage-status"><span class="nav-dot READY" aria-hidden="true"></span><span>${escapeHtml(t("repurpose.nav.local"))}</span></span>
    </button>`;
}

export function renderDemoGuide(summary) {
  const approved = summary.approved_content_sha256 === summary.content_sha256;
  const step = approved ? "approved" : summary.draft_exists ? "saved" : "edit";
  return `
    <section class="stage-guide demo-guide" aria-labelledby="stage-guide-title">
      <div class="stage-guide-heading">
        <div>
          <span class="eyebrow">${escapeHtml(t("demo.label"))}</span>
          <h2 id="stage-guide-title">${escapeHtml(t(`demo.${step}.title`))}</h2>
          <p>${escapeHtml(t(`demo.${step}.body`))}</p>
        </div>
      </div>
      ${approved ? `
        <div class="stage-guide-actions">
          <button type="button" class="primary" data-action="navigate" data-view="scenes">${escapeHtml(t("demo.scenes"))}</button>
          <button type="button" data-action="navigate" data-view="history">${escapeHtml(t("demo.history"))}</button>
        </div>` : ""}
    </section>`;
}

export function renderStageGuide(workflow, view) {
  const stage = workflowStageForView(workflow, view);
  if (!stage) return "";
  const hasBlockers = (stage.blockers || []).length > 0;
  return `
    <section class="stage-guide" aria-labelledby="stage-guide-title">
      <div class="stage-guide-heading">
        <div>
          <span class="eyebrow">${escapeHtml(t("workflow.stage_label"))}</span>
          <h2 id="stage-guide-title">${escapeHtml(t(`workflow.${stage.key}.title`))}</h2>
          <p>${escapeHtml(t(`workflow.${stage.key}.description`))}</p>
        </div>
        ${badge(translateStatus(stage.state), statusClass(stage.state))}
      </div>
      <div class="stage-guide-facts">
        <div><strong>${escapeHtml(t("workflow.completion"))}</strong><span>${escapeHtml(stageCompletion(stage))}</span></div>
        <div class="${hasBlockers ? "has-blocker" : ""}"><strong>${escapeHtml(t("workflow.blockers"))}</strong><span>${escapeHtml(hasBlockers ? t(`workflow.${stage.key}.blocker`) : t("workflow.no_blockers"))}</span></div>
        <div><strong>${escapeHtml(t("workflow.next"))}</strong><span>${escapeHtml(stageAction(stage))}</span></div>
      </div>
      <div class="stage-guide-actions">
        <button class="primary" type="button" data-action="navigate" data-view="${escapeHtml(stage.primary_view)}">${escapeHtml(stageAction(stage))}</button>
        <button type="button" data-action="learn-stage" data-stage="${escapeHtml(stage.key)}">${escapeHtml(t("workflow.learn"))}</button>
      </div>
    </section>`;
}

export function renderProjects(
  projects,
  { search = "", statusFilter = "active", registryError = null } = {},
) {
  const normalizedSearch = search.trim().toLocaleLowerCase();
  const visible = projects.filter((project) => {
    const matchesSearch = !normalizedSearch || [project.title, project.topic_id]
      .some((value) => String(value || "").toLocaleLowerCase().includes(normalizedSearch));
    const matchesFilter = statusFilter === "all"
      || (statusFilter === "active" && !project.archived)
      || (statusFilter === "archived" && project.archived)
      || project.health === statusFilter;
    return matchesSearch && matchesFilter;
  });
  return `
    <section class="view">
      ${viewHeader(t("projects.title"), t("projects.count", { count: projects.length }), `
        <button class="primary" type="button" data-action="create-project">${escapeHtml(t("projects.empty.action"))}</button>
      `)}
      ${registryError ? `<div class="error-banner">${escapeHtml(registryError)} Open Doctor to inspect and rebuild the registry.</div>` : ""}
      <div class="project-tools">
        <label>${escapeHtml(t("projects.search.label"))}
          <input id="project-search" value="${escapeHtml(search)}" placeholder="${escapeHtml(t("projects.search.placeholder"))}">
        </label>
        <label>${escapeHtml(t("common.status"))}
          <select id="project-status-filter">
            ${[
              ["active", t("projects.filter.active")],
              ["all", t("projects.filter.all")],
              ["archived", t("projects.filter.archived")],
              ["HEALTHY", t("projects.filter.healthy")],
              ["DRAFTS", t("projects.filter.drafts")],
              ["STALE", t("projects.filter.stale")],
              ["BROKEN", t("projects.filter.broken")],
            ].map(([value, label]) => `<option value="${value}" ${statusFilter === value ? "selected" : ""}>${label}</option>`).join("")}
          </select>
        </label>
      </div>
      ${visible.length ? `
        <div class="project-grid">
          ${visible.map(renderProjectCard).join("")}
        </div>` : `
        <div class="panel empty-state">
          ${projects.length
            ? escapeHtml(t("projects.no_match"))
            : `<div class="empty-projects-hero"><div class="empty-illustration" aria-hidden="true">▶</div><h2>${escapeHtml(t("projects.empty.title"))}</h2><p>${escapeHtml(t("projects.empty.body"))}</p><button class="primary" type="button" data-action="create-project">${escapeHtml(t("projects.empty.action"))}</button></div>`}
        </div>`}
    </section>`;
}

function renderProjectCard(project) {
  const lastJob = project.last_job;
  return `
    <article class="project-card">
      <div>
        <h2>${escapeHtml(project.title)}</h2>
        <div class="project-stage-label">${escapeHtml(t("projects.card.stage"))}: ${escapeHtml(viewLabel(project.current_stage))}</div>
      </div>
      <div class="badge-row">
        ${badge(project.status)}
        ${badge(project.current_stage)}
        ${badge(project.health)}
        ${project.draft_count ? badge(`${project.draft_count} drafts`, "draft") : ""}
        ${project.stale_count ? badge(`${project.stale_count} stale`, "stale") : ""}
        ${badge(project.validation_state)}
      </div>
      <div class="timestamp">
        ${escapeHtml(t("projects.card.modified", { date: formatLocalizedDate(project.last_modified) }))}
        ${lastJob ? ` / ${escapeHtml(lastJob.operation)}: ${escapeHtml(lastJob.status)}` : ""}
      </div>
      ${project.error ? `<div class="error-banner">${escapeHtml(project.error)}</div>` : ""}
      <div class="inline-actions">
        <button class="primary" type="button" data-action="open-project"
                data-topic-id="${escapeHtml(project.topic_id)}"
                ${project.error ? "disabled" : ""}>${escapeHtml(t("common.open"))}</button>
        <button type="button" data-action="rename-project" data-topic-id="${escapeHtml(project.topic_id)}" data-title="${escapeHtml(project.title)}">${escapeHtml(t("projects.card.rename"))}</button>
        <button type="button" data-action="duplicate-project" data-topic-id="${escapeHtml(project.topic_id)}" data-title="${escapeHtml(project.title)}">${escapeHtml(t("projects.card.duplicate"))}</button>
        <button type="button" data-action="backup-project" data-topic-id="${escapeHtml(project.topic_id)}">${escapeHtml(t("projects.card.backup"))}</button>
        ${project.archived
          ? `<button type="button" data-action="unarchive-project" data-topic-id="${escapeHtml(project.topic_id)}">${escapeHtml(t("projects.card.unarchive"))}</button>`
          : `<button type="button" data-action="archive-project" data-topic-id="${escapeHtml(project.topic_id)}">${escapeHtml(t("projects.card.archive"))}</button>`}
        <button class="danger" type="button" data-action="delete-project" data-topic-id="${escapeHtml(project.topic_id)}">${escapeHtml(t("projects.card.delete"))}</button>
      </div>
    </article>`;
}

export function renderContext(context) {
  const counts = countText(context.content);
  return `
    <section class="view">
      ${viewHeader(t("context.title"), t("context.subtitle"), `
        <button class="primary" type="button" data-action="save-context">${escapeHtml(t("common.save"))}</button>
      `)}
      <div class="metrics">
        ${metric(t("metric.words"), counts.words)}
        ${metric(t("metric.characters"), counts.characters)}
        ${metric(t("metric.lines"), context.line_count)}
        ${metric(t("metric.modified"), formatLocalizedDate(context.modified_at))}
      </div>
      <div class="editor-panel">
        <div class="editor-heading">
          <h2>context.txt</h2>
          <span class="mono">${shortHash(context.content_sha256)}</span>
        </div>
        <div class="editor-body">
          <textarea id="context-editor" class="code-editor" data-dirty="true">${escapeHtml(context.content)}</textarea>
        </div>
      </div>
    </section>`;
}

export function renderSources(payload) {
  const sources = payload.sources || [];
  return `
    <section class="view wide">
      ${viewHeader(t("sources.title"), t("sources.subtitle"))}
      <div class="split-layout">
        <div>
          <div class="panel">
            <div class="panel-heading"><h2>${escapeHtml(t("sources.paste.title"))}</h2></div>
            <div class="field-grid three" style="margin-top: 12px">
              <label>${escapeHtml(t("sources.field.title"))}<input id="source-new-title" placeholder="${escapeHtml(t("sources.field.title.placeholder"))}"></label>
              <label>${escapeHtml(t("sources.field.date"))}<input id="source-new-date" type="date"></label>
              <label>${escapeHtml(t("sources.field.author"))}<input id="source-new-author"></label>
              <label class="full-span">${escapeHtml(t("sources.field.url"))}<input id="source-new-url" type="url" placeholder="https://..."></label>
              <label>${escapeHtml(t("sources.field.trust"))}
                <select id="source-new-trust">${trustOptions("unknown")}</select>
              </label>
              <label class="full-span">${escapeHtml(t("sources.field.notes"))}<input id="source-new-notes"></label>
              <label class="full-span">${escapeHtml(t("sources.field.text"))}<textarea id="source-new-content" rows="10" placeholder="${escapeHtml(t("sources.field.text.placeholder"))}"></textarea></label>
            </div>
            <button class="primary" type="button" data-action="add-paste-source">${escapeHtml(t("sources.add"))}</button>
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>${escapeHtml(t("sources.import.title"))}</h2></div>
            <div class="field-grid three" style="margin-top: 12px">
              <label>${escapeHtml(t("sources.field.title_optional"))}<input id="source-import-title"></label>
              <label>${escapeHtml(t("sources.field.trust"))}<select id="source-import-trust">${trustOptions("unknown")}</select></label>
              <label>${escapeHtml(t("sources.import.formats"))}<input id="source-import-file" type="file" accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf"></label>
            </div>
            <button type="button" data-action="import-source">${escapeHtml(t("sources.import.action"))}</button>
          </div>
        </div>
        <aside class="source-list">
          ${sources.length ? sources.map(renderSourceCard).join("") : `<div class="panel empty-state"><h2>${escapeHtml(t("sources.empty.title"))}</h2><p>${escapeHtml(t("sources.empty.body"))}</p></div>`}
        </aside>
      </div>
      <div class="info-banner">${escapeHtml(t("sources.safety"))}</div>
    </section>`;
}

export function renderHelpCenter() {
  return `
    <section class="view help-center">
      ${viewHeader(t("help.title"), t("help.subtitle"), `
        <button class="primary" type="button" data-action="start-first-video-guide">${escapeHtml(t("help.first_video.action"))}</button>
      `)}
      <div class="help-intro panel">
        <div class="help-intro-mark" aria-hidden="true">?</div>
        <div><h2>${escapeHtml(t("help.welcome.title"))}</h2><p>${escapeHtml(t("help.welcome.body"))}</p></div>
      </div>
      <nav class="help-grid" aria-label="${escapeHtml(t("help.title"))}">
        ${HELP_SECTIONS.map((section, index) => `
          <a class="help-card" href="#help-${escapeHtml(section.id)}">
            <span>${String(index + 1).padStart(2, "0")}</span>
            <strong>${escapeHtml(t(section.titleKey))}</strong>
            <small>${escapeHtml(t(section.summaryKey))}</small>
          </a>
        `).join("")}
      </nav>
      <div class="help-articles">
        ${HELP_SECTIONS.map((section) => `
          <article id="help-${escapeHtml(section.id)}" class="panel help-article">
            <h2>${escapeHtml(t(section.titleKey))}</h2>
            <p>${escapeHtml(t(section.bodyKey))}</p>
          </article>
        `).join("")}
      </div>
    </section>`;
}

export function renderProjectOverview(project, workspace, workflow, projectSpec) {
  const stages = workflow?.stages || [];
  const readyCount = stages.filter((stage) => stage.state === "READY").length;
  const nextStage = stages.find((stage) => stage.state !== "READY") || stages.at(-1);
  const config = projectSpec?.config?.script || {};
  const durationMinutes = Math.round(Number(config.target_duration_sec || 0) / 60);
  const produceStage = stages.find((stage) => stage.key === "produce");
  const latest = {
    script: workspace?.final_script?.summary?.available,
    audio: produceStage?.evidence?.checks?.["audio.attached"] === "READY",
    render: workspace?.render?.current_video_revision,
    export: workspace?.exports?.exports?.length,
  };
  return `
    <section class="view project-overview">
      ${viewHeader(project?.title || t("overview.title"), t("overview.title"), `
        <button class="primary" type="button" data-action="navigate" data-view="${escapeHtml(nextStage?.primary_view || "context")}">${escapeHtml(t("common.continue"))}</button>
      `)}
      <div class="overview-hero panel">
        <div>
          <span class="eyebrow">${escapeHtml(t("overview.progress"))}</span>
          <strong class="overview-progress-value">${readyCount} / ${stages.length || 7}</strong>
          <div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="${stages.length || 7}" aria-valuenow="${readyCount}">
            <span style="width:${stages.length ? (readyCount / stages.length) * 100 : 0}%"></span>
          </div>
        </div>
        <dl class="project-facts">
          <div><dt>${escapeHtml(t("projects.card.duration"))}</dt><dd>${durationMinutes || "—"} ${escapeHtml(t("duration.minutes_short"))}</dd></div>
          <div><dt>${escapeHtml(t("projects.card.language"))}</dt><dd>${escapeHtml(localizeProjectLanguage(config.language))}</dd></div>
          <div><dt>${escapeHtml(t("project.field.style"))}</dt><dd>${escapeHtml(localizeProjectStyle(config.style))}</dd></div>
        </dl>
      </div>
      ${nextStage ? `
        <section class="next-action-card" aria-labelledby="next-action-title">
          <div>
            <span class="eyebrow">${escapeHtml(t("overview.next"))}</span>
            <h2 id="next-action-title">${escapeHtml(t(`workflow.${nextStage.key}.title`))}</h2>
            <p>${escapeHtml(t(`workflow.${nextStage.key}.description`))}</p>
          </div>
          <button class="primary" type="button" data-action="navigate" data-view="${escapeHtml(nextStage.primary_view)}">${escapeHtml(stageAction(nextStage))}</button>
        </section>` : ""}
      <section class="overview-stage-section">
        <div class="section-title-row"><div><span class="eyebrow">${escapeHtml(t("workflow.title"))}</span><h2>${escapeHtml(t("overview.all_stages"))}</h2></div></div>
        <div class="overview-stage-grid">
          ${stages.map((stage, index) => renderOverviewStage(stage, index)).join("")}
        </div>
      </section>
      <section class="latest-grid" aria-label="${escapeHtml(t("overview.latest_results"))}">
        ${overviewLatestCard("script", latest.script, "final")}
        ${overviewLatestCard("audio", latest.audio, "audio")}
        ${overviewLatestCard("render", latest.render, "export", project?.topic_id)}
        ${overviewLatestCard("export", latest.export, "export")}
      </section>
      <details class="technical-details panel">
        <summary>${escapeHtml(t("overview.technical_details"))}</summary>
        <dl class="detail-list">
          <div><dt>${escapeHtml(t("overview.internal_id"))}</dt><dd class="mono">${escapeHtml(project?.topic_id || workflow?.topic_id || "—")}</dd></div>
          <div><dt>${escapeHtml(t("overview.specification"))}</dt><dd class="mono">${escapeHtml(shortHash(projectSpec?.spec_sha256))}</dd></div>
        </dl>
      </details>
    </section>`;
}

function renderOverviewStage(stage, index) {
  const blockers = stage.blockers || [];
  return `
    <article class="overview-stage-card ${statusClass(stage.state)}">
      <div class="stage-card-top">
        <span class="stage-number">${index + 1}</span>
        ${badge(translateStatus(stage.state), statusClass(stage.state))}
      </div>
      <h3>${escapeHtml(t(`workflow.${stage.key}.title`))}</h3>
      <p>${escapeHtml(t(`workflow.${stage.key}.description`))}</p>
      <div class="stage-completion"><strong>${escapeHtml(t("workflow.completion"))}</strong><span>${escapeHtml(stageCompletion(stage))}</span></div>
      ${blockers.length ? `<div class="stage-blocker"><strong>${escapeHtml(t("workflow.blockers"))}</strong><span>${escapeHtml(t(`workflow.${stage.key}.blocker`))}</span></div>` : ""}
      <div class="stage-card-actions">
        <button type="button" data-action="navigate" data-view="${escapeHtml(stage.primary_view)}">${escapeHtml(stageAction(stage))}</button>
        <button class="text-button" type="button" data-action="learn-stage" data-stage="${escapeHtml(stage.key)}">${escapeHtml(t("workflow.learn"))}</button>
      </div>
    </article>`;
}

function stageCompletion(stage) {
  const evidence = stage.evidence || {};
  if (stage.key === "project") return evidence.context_available ? t("overview.complete.project") : t("overview.incomplete.project");
  if (stage.key === "research") return t("overview.sources_count", { count: evidence.source_count || 0 });
  if (stage.key === "write") return t("overview.artifacts_count", { count: evidence.artifacts_with_progress || 0 });
  if (stage.key === "review") return evidence.stale ? t("status.stale") : translateStatus(stage.state);
  if (stage.key === "render") return evidence.validated_video ? t("overview.complete.render") : t("overview.incomplete.render");
  if (stage.key === "deliver") return t("overview.exports_count", { count: evidence.export_count || 0 });
  return translateStatus(stage.state);
}

function stageAction(stage) {
  if (stage.state === "READY") return t("workflow.action.review");
  const key = `workflow.${stage.key}.action`;
  const value = t(key);
  return value.startsWith("⟦") ? t("common.continue") : value;
}

function overviewLatestCard(kind, available, view, topicId = null) {
  const videoPreview = kind === "render" && available && topicId
    ? `<video class="latest-video-preview" controls preload="metadata" src="/api/topics/${encodeURIComponent(topicId)}/render/video/content" aria-label="${escapeHtml(t("deliver.preview_label"))}"></video>`
    : "";
  return `
    <article class="latest-card ${available ? "available" : ""}">
      <span class="latest-icon" aria-hidden="true">${{ script: "Aa", audio: "◖", render: "▶", export: "↗" }[kind]}</span>
      <div><h3>${escapeHtml(t(`overview.latest_${kind}`))}</h3><p>${escapeHtml(available ? t("common.ready") : t("overview.none_yet"))}</p></div>
      ${videoPreview}
      <button type="button" data-action="navigate" data-view="${escapeHtml(view)}">${escapeHtml(t("common.open"))}</button>
    </article>`;
}

function localizeProjectLanguage(value) {
  const normalized = String(value || "").toLowerCase();
  if (normalized.startsWith("ru") || normalized === "russian") return t("language.russian");
  if (normalized.startsWith("en") || normalized === "english") return t("language.english");
  return value || "—";
}

function localizeProjectStyle(value) {
  const aliases = {
    science_documentary: "documentary",
    educational_explainer: "educational",
    noir_narrative: "mystery",
  };
  const key = aliases[value] || value;
  const translated = t(`style.${key}`);
  return translated.startsWith("⟦") ? (value || "—") : translated;
}

function renderSourceCard(source) {
  const id = escapeHtml(source.source_id);
  return `
    <article class="panel source-card">
      <div class="panel-heading">
        <div><strong>${escapeHtml(source.title)}</strong><div class="mono">${id}</div></div>
        ${badge(source.enabled ? source.trust : "DISABLED")}
      </div>
      <div class="timestamp">${escapeHtml(source.source_type)} / ${escapeHtml(source.char_count)} chars / ${shortHash(source.checksum)}</div>
      <p>${escapeHtml(source.content_preview)}</p>
      <div class="field-grid">
        <label>${escapeHtml(t("sources.field.title"))}<input id="source-${id}-title" value="${escapeHtml(source.title)}"></label>
        <label>${escapeHtml(t("sources.field.date"))}<input id="source-${id}-date" type="date" value="${escapeHtml(source.source_date || "")}"></label>
        <label>${escapeHtml(t("sources.field.author"))}<input id="source-${id}-author" value="${escapeHtml(source.author || "")}"></label>
        <label>${escapeHtml(t("sources.field.url_short"))}<input id="source-${id}-url" type="url" value="${escapeHtml(source.url || "")}"></label>
        <label>${escapeHtml(t("sources.field.trust"))}<select id="source-${id}-trust">${trustOptions(source.trust)}</select></label>
        <label><input id="source-${id}-enabled" type="checkbox" ${source.enabled ? "checked" : ""}> ${escapeHtml(t("sources.enabled"))}</label>
        <label class="full-span">${escapeHtml(t("sources.field.notes"))}<input id="source-${id}-notes" value="${escapeHtml(source.notes || "")}"></label>
      </div>
      <button type="button" data-action="save-source" data-source-id="${id}">${escapeHtml(t("sources.save_metadata"))}</button>
    </article>`;
}

function trustOptions(selected) {
  return ["unknown", "low", "medium", "high"]
    .map((value) => `<option value="${value}" ${selected === value ? "selected" : ""}>${escapeHtml(t(`sources.trust.${value}`))}</option>`)
    .join("");
}

export function renderPrompts(prompt, preview = null, mode = "simple", projectSpec = null) {
  const active = prompt.active;
  const schema = active.variable_schema || {};
  const variables = Object.entries(schema);
  const advanced = mode === "advanced";
  return `
    <section class="view wide">
      ${viewHeader(t("prompt.title"), t("prompt.subtitle"), `
        ${advanced ? `
          <button class="secondary" type="button" data-action="reset-prompt">${escapeHtml(t("prompt.reset"))}</button>
          <button class="secondary" type="button" data-action="preview-prompt">${escapeHtml(t("prompt.preview.action"))}</button>
          <button class="primary" type="button" data-action="save-prompt">${escapeHtml(t("prompt.save"))}</button>
        ` : `<button class="primary" type="button" data-action="navigate" data-view="settings">${escapeHtml(t("prompt.profile.edit"))}</button>`}
      `)}
      <div class="prompt-mode-row">
        <div class="segmented" aria-label="${escapeHtml(t("prompt.mode.label"))}">
          <button type="button" data-action="prompt-mode" data-mode="simple" class="${advanced ? "" : "active"}">${escapeHtml(t("common.simple"))}</button>
          <button type="button" data-action="prompt-mode" data-mode="advanced" class="${advanced ? "active" : ""}">${escapeHtml(t("common.advanced"))}</button>
        </div>
        <p>${escapeHtml(t(advanced ? "prompt.mode.advanced.help" : "prompt.mode.simple.help"))}</p>
      </div>
      <div class="segmented prompt-stage-tabs">
        ${["outline", "scene_plan", "scene_script"].map((stage) => `
          <button type="button" data-action="select-prompt-stage" data-stage="${stage}"
                  class="${prompt.stage === stage ? "active" : ""}">
            ${escapeHtml(t(`prompt.stage.${stage}`))}
          </button>`).join("")}
      </div>
      ${advanced
        ? renderAdvancedPromptEditor(prompt, preview, variables)
        : renderSimplePromptEditor(prompt, preview, projectSpec)}
    </section>`;
}

function renderSimplePromptEditor(prompt, preview, projectSpec) {
  const script = projectSpec?.config?.script || {};
  const quality = script.quality || {};
  const generation = script.generation || {};
  const creativity = Number(generation.temperature ?? 0.7);
  const creativityLabel = creativity < 0.5
    ? t("prompt.creativity.focused")
    : creativity > 1.1
    ? t("prompt.creativity.exploratory")
    : t("prompt.creativity.balanced");
  return `
    <div class="prompt-simple-layout">
      <section class="panel prompt-story-card">
        <div class="panel-heading">
          <div><span class="eyebrow">${escapeHtml(t("prompt.simple.eyebrow"))}</span><h2>${escapeHtml(t("prompt.story_instructions"))}</h2></div>
          ${badge(prompt.validation.valid ? t("status.ready") : t("status.failed"), prompt.validation.valid ? "ready" : "failed")}
        </div>
        <p class="muted">${escapeHtml(t("prompt.story_instructions.help"))}</p>
        <div class="prompt-instruction-summary">
          <p>${escapeHtml(t(`prompt.simple.${prompt.stage}.summary`))}</p>
          <p class="muted">${escapeHtml(t("prompt.simple.template_hidden"))}</p>
        </div>
      </section>
      <aside class="prompt-profile-card panel">
        <div class="panel-heading"><h2>${escapeHtml(t("prompt.profile.title"))}</h2><button type="button" data-action="navigate" data-view="settings">${escapeHtml(t("prompt.profile.edit"))}</button></div>
        <dl class="prompt-profile-grid">
          <div><dt>${escapeHtml(t("prompt.tone"))}</dt><dd>${escapeHtml(translatePromptProfileValue("tone", script.tone))}</dd></div>
          <div><dt>${escapeHtml(t("prompt.audience"))}</dt><dd>${escapeHtml(quality.target_audience || t("prompt.value.default"))}</dd></div>
          <div><dt>${escapeHtml(t("prompt.style"))}</dt><dd>${escapeHtml(translatePromptProfileValue("style", script.style))}</dd></div>
          <div><dt>${escapeHtml(t("prompt.facts"))}</dt><dd>${escapeHtml(t("prompt.facts.value", { count: quality.min_factual_claims_per_100_words ?? 0 }))}</dd></div>
          <div><dt>${escapeHtml(t("prompt.creativity"))}</dt><dd>${escapeHtml(creativityLabel)}</dd></div>
        </dl>
      </aside>
      ${renderPromptPreview(preview)}
    </div>`;
}

function translatePromptProfileValue(kind, value) {
  if (!value) return t("prompt.value.default");
  const knownValues = {
    "tone:serious, narrative": "tone.serious_narrative",
    "style:documentary": "style.documentary",
    "style:cinematic_documentary": "style.cinematic_documentary",
    "style:educational": "style.educational",
    "style:historical": "style.historical",
    "style:science": "style.science",
    "style:mystery": "style.mystery",
    "style:true_crime": "style.true_crime",
  };
  const key = knownValues[`${kind}:${value}`];
  return key ? t(key) : value;
}

function renderAdvancedPromptEditor(prompt, preview, variables) {
  const active = prompt.active;
  return `
    <div class="split-layout prompt-advanced-layout">
      <div class="editor-panel">
        <div class="editor-heading">
          <h2>${escapeHtml(active.name)}</h2>
          <div class="badge-row">${badge(active.scope === "default" ? t("status.default") : t("status.project_specific"))}${badge(translateStatus(prompt.validation.valid ? "VALID" : "INVALID"))}</div>
        </div>
        <div class="editor-body field-grid">
          <label>${escapeHtml(t("prompt.name"))}<input id="prompt-name" data-dirty="true" value="${escapeHtml(active.name)}"></label>
          <label>${escapeHtml(t("prompt.description"))}<input id="prompt-description" data-dirty="true" value="${escapeHtml(active.description)}"></label>
          <label class="full-span">${escapeHtml(t("prompt.system_template"))}<textarea id="prompt-system" class="code-editor" data-dirty="true">${escapeHtml(active.system_template)}</textarea></label>
          <label class="full-span">${escapeHtml(t("prompt.user_template"))}<textarea id="prompt-user" class="code-editor" data-dirty="true">${escapeHtml(active.user_template)}</textarea></label>
          <label class="full-span">${escapeHtml(t("prompt.variable_schema"))}<textarea id="prompt-schema" class="code-editor" data-dirty="true">${escapeHtml(JSON.stringify(active.variable_schema || {}, null, 2))}</textarea></label>
        </div>
      </div>
      <aside>
        ${renderPromptVariables(variables)}
        ${renderPromptPreview(preview)}
        ${renderPromptHistory(prompt)}
      </aside>
    </div>`;
}

function renderPromptVariables(variables) {
  return `
    <div class="panel prompt-variable-panel">
      <div class="panel-heading"><h2>${escapeHtml(t("prompt.variables"))}</h2><span class="badge">${variables.length}</span></div>
      <p class="muted">${escapeHtml(t("prompt.variables.help"))}</p>
      <div class="prompt-variable-list">
        ${variables.length ? variables.map(([name, definition]) => `
          <label class="prompt-variable-card">
            <span class="prompt-variable-name">{{ ${escapeHtml(name)} }}</span>
            <span>${escapeHtml(promptVariableMeaning(name))}</span>
            <small>${escapeHtml(t("prompt.variable.example"))}: ${escapeHtml(promptVariableDefault(definition) || t("prompt.value.generated"))}</small>
            <em>${escapeHtml(definition.required === false ? t("prompt.variable.optional") : t("prompt.variable.required"))}</em>
            <input class="prompt-variable" data-variable="${escapeHtml(name)}" value="${escapeHtml(promptVariableDefault(definition))}">
          </label>`).join("") : `<div class="empty-state">${escapeHtml(t("prompt.variables.empty"))}</div>`}
      </div>
    </div>`;
}

function promptVariableMeaning(name) {
  const translated = t(`prompt.variable.${name}.meaning`);
  return translated.startsWith("⟦") ? t("prompt.variable.generic.meaning") : translated;
}

function renderPromptPreview(preview) {
  return `
    <div class="panel prompt-preview-card">
      <div class="panel-heading"><div><span class="eyebrow">${escapeHtml(t("prompt.preview.eyebrow"))}</span><h2>${escapeHtml(t("prompt.preview.title"))}</h2></div>${preview ? badge("PREVIEW") : ""}</div>
      <p class="muted">${escapeHtml(t("prompt.preview.help"))}</p>
      ${preview ? `
        <details open><summary>${escapeHtml(t("prompt.preview.system"))}</summary><pre>${escapeHtml(preview.system_text)}</pre></details>
        <details open><summary>${escapeHtml(t("prompt.preview.user"))}</summary><pre>${escapeHtml(preview.user_text)}</pre></details>` :
        `<div class="empty-state"><p>${escapeHtml(t("prompt.preview.empty"))}</p><button type="button" data-action="preview-prompt">${escapeHtml(t("prompt.preview.action"))}</button></div>`}
    </div>`;
}

function renderPromptHistory(prompt) {
  const revisions = prompt.revisions || [];
  const activeId = prompt.active?.prompt_revision_id;
  return `
    <div class="panel prompt-history-panel">
      <div class="panel-heading">
        <div><span class="eyebrow">${escapeHtml(t("prompt.advanced_only"))}</span><h2>${escapeHtml(t("prompt.history.title"))}</h2></div>
        <button type="button" data-action="load-prompt-history">${escapeHtml(t("prompt.history.refresh"))}</button>
      </div>
      <p class="muted">${escapeHtml(t("prompt.history.help"))}</p>
      <div class="revision-list">
        ${revisions.length ? revisions.slice().reverse().map((revision) => {
          const originalIndex = revisions.findIndex((item) => item.prompt_revision_id === revision.prompt_revision_id);
          const current = revision.prompt_revision_id === activeId;
          return `
          <article class="revision-item friendly-revision">
            <div class="status-row"><strong>${escapeHtml(t("prompt.history.revision", { number: originalIndex + 1 }))}</strong>${badge(current ? t("status.current") : t("status.previous"), current ? "ready" : "")}</div>
            <span class="timestamp">${escapeHtml(formatLocalizedDate(revision.created_at))}</span>
            <span>${escapeHtml(t("prompt.history.created_by"))}: ${escapeHtml(promptRevisionAuthor(revision))}</span>
            <div class="inline-actions">
              <button type="button" data-action="compare-prompt" data-revision-id="${escapeHtml(revision.prompt_revision_id)}">${escapeHtml(t("prompt.history.compare"))}</button>
              <button type="button" data-action="restore-prompt" data-revision-id="${escapeHtml(revision.prompt_revision_id)}" ${current ? "disabled" : ""}>${escapeHtml(t("prompt.history.restore"))}</button>
            </div>
            <details class="technical-details"><summary>${escapeHtml(t("common.details"))}</summary><dl class="detail-list"><div><dt>${escapeHtml(t("prompt.history.raw_id"))}</dt><dd class="mono">${escapeHtml(revision.prompt_revision_id)}</dd></div><div><dt>${escapeHtml(t("prompt.name"))}</dt><dd>${escapeHtml(revision.name)}</dd></div></dl></details>
          </article>`;
        }).join("") : `<div class="empty-state">${escapeHtml(t("prompt.history.empty"))}</div>`}
      </div>
      ${prompt.diff ? `<pre class="diff-view" style="margin-top: 12px">${escapeHtml(prompt.diff)}</pre>` : ""}
    </div>`;
}

function promptRevisionAuthor(revision) {
  const metadata = revision.metadata || {};
  if (metadata.restored_from_revision_id) return t("prompt.history.author.restored");
  if (revision.scope === "default") return t("prompt.history.author.default");
  if (metadata.migrated || metadata.generated) return t("prompt.history.author.generated");
  return t("prompt.history.author.user");
}

export function renderOutline(outline, mode, revisions = []) {
  const content = outline.outline;
  const summary = outline.summary;
  return `
    <section class="view wide">
      ${viewHeader(t("outline.title"), t("outline.subtitle"), `
        <button class="secondary" type="button" data-action="generate-outline">${escapeHtml(t("common.generate"))}</button>
        <button class="secondary" type="button" data-action="save-outline">${escapeHtml(t("common.save_draft"))}</button>
        <button class="primary" type="button" data-action="approve-outline" ${content ? "" : "disabled"}>${escapeHtml(t("common.approve"))}</button>
      `)}
      ${staleBanner(summary)}
      <div class="editor-panel">
        <div class="editor-heading">
          <div class="status-row">
            <h2>${escapeHtml(t("outline.editor"))}</h2>
            ${badge(translateStatus(artifactStatus(summary)))}
            <span class="mono">${shortHash(summary.content_sha256)}</span>
          </div>
          <div class="segmented">
            <button type="button" data-action="outline-mode" data-mode="structured" class="${mode === "structured" ? "active" : ""}">${escapeHtml(t("outline.mode.structured"))}</button>
            <button type="button" data-action="outline-mode" data-mode="raw" class="${mode === "raw" ? "active" : ""}">${escapeHtml(t("outline.mode.raw"))}</button>
          </div>
        </div>
        <div class="editor-body">
          ${content ? (mode === "raw" ? renderOutlineRaw(content) : renderOutlineStructured(content)) : `
            <div class="empty-state"><h2>${escapeHtml(t("outline.empty.title"))}</h2><p>${escapeHtml(t("outline.empty.body"))}</p>
              <button class="primary" type="button" data-action="generate-outline">${escapeHtml(t("outline.empty.action"))}</button>
            </div>`}
        </div>
      </div>
      ${renderArtifactVersions(revisions, summary, "outline", "outline")}
    </section>`;
}

function renderOutlineRaw(content) {
  return `<textarea id="outline-raw" class="code-editor" data-dirty="true">${escapeHtml(JSON.stringify(content, null, 2))}</textarea>`;
}

function renderOutlineStructured(content) {
  const sections = Array.isArray(content.sections) ? content.sections : [];
  return `
    <div class="field-grid three">
      <label>${escapeHtml(t("sources.field.title"))}
        <input id="outline-title" data-dirty="true" value="${escapeHtml(content.title)}">
      </label>
      <label>${escapeHtml(t("project.field.language"))}
        <input id="outline-language" data-dirty="true" value="${escapeHtml(content.language)}">
      </label>
      <label>${escapeHtml(t("project.field.style"))}
        <input id="outline-style" data-dirty="true" value="${escapeHtml(content.style)}">
      </label>
      <label>${escapeHtml(t("outline.duration_seconds"))}
        <input id="outline-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(content.target_duration_sec)}">
      </label>
    </div>
    <div class="panel-heading" style="margin-top: 20px">
      <h2>${escapeHtml(t("outline.sections"))}</h2>
      <button type="button" data-action="add-outline-section">${escapeHtml(t("outline.add_section"))}</button>
    </div>
    <div id="outline-sections" class="panel" style="padding: 0; margin-top: 10px">
      ${sections.map((section, index) => renderOutlineSection(section, index)).join("")}
    </div>`;
}

function renderOutlineSection(section, index) {
  return `
    <div class="section-editor" data-section-index="${index}" data-section-id="${escapeHtml(section.id)}">
      <div class="section-heading">
        <strong>${index + 1}. ${escapeHtml(section.title || section.id)}</strong>
        <button class="icon-button compact" type="button" data-action="remove-outline-section" data-index="${index}" title="${escapeHtml(t("outline.remove_section"))}" aria-label="${escapeHtml(t("outline.remove_section"))}">&times;</button>
      </div>
      <div class="field-grid">
        <label>${escapeHtml(t("outline.stable_id"))}
          <input data-field="id" data-dirty="true" value="${escapeHtml(section.id)}">
        </label>
        <label>${escapeHtml(t("sources.field.title"))}
          <input data-field="title" data-dirty="true" value="${escapeHtml(section.title)}">
        </label>
        <label class="full-span">${escapeHtml(t("outline.purpose"))}
          <textarea data-field="purpose" data-dirty="true">${escapeHtml(section.purpose)}</textarea>
        </label>
        <label class="full-span">${escapeHtml(t("outline.key_points"))}
          <textarea data-field="key_points" data-dirty="true">${escapeHtml((section.key_points || []).join("\n"))}</textarea>
        </label>
        <label>${escapeHtml(t("outline.estimated_duration"))}
          <input type="number" min="1" data-field="estimated_duration_sec" data-dirty="true" value="${escapeHtml(section.estimated_duration_sec)}">
        </label>
      </div>
    </div>`;
}

export function renderScenes(sceneList, selectedSceneId, outline) {
  const scenes = sceneList.scenes || [];
  const selected = scenes.find((item) => item.scene_id === selectedSceneId) || scenes[0];
  return `
    <section class="view wide">
      ${viewHeader(t("scenes.title"), t("scenes.count", { count: scenes.length }), `
        <button class="secondary" type="button" data-action="generate-scenes">${escapeHtml(t("scenes.generate"))}</button>
        <button class="secondary" type="button" data-action="add-scene" ${sceneList.scene_plan_content_sha256 ? "" : "disabled"}>${escapeHtml(t("scenes.add"))}</button>
        <button class="primary" type="button" data-action="approve-all-scenes" ${scenes.length ? "" : "disabled"}>${escapeHtml(t("scenes.approve_all"))}</button>
      `)}
      ${staleBanner(sceneList.scene_plan_summary)}
      <div class="scene-layout">
        <aside class="panel">
          <div class="scene-list">
            ${scenes.length ? scenes.map((item, index) => `
              <button class="scene-list-item ${selected?.scene_id === item.scene_id ? "active" : ""}"
                      type="button" data-action="select-scene" data-scene-id="${escapeHtml(item.scene_id)}">
                <span class="scene-number">${escapeHtml(t("scenes.scene_number", { number: String(index + 1).padStart(2, "0") }))}</span>
                <strong>${escapeHtml(item.scene?.title || t("scenes.untitled"))}</strong>
                <span>${badge(translateStatus(artifactStatus(item.summary)))}</span>
              </button>`).join("") : `<div class="muted">${escapeHtml(t("scenes.empty.short"))}</div>`}
          </div>
        </aside>
        <div>
          ${selected ? renderSceneEditor(selected, scenes, outline) : `
            <div class="panel empty-state"><h2>${escapeHtml(t("scenes.empty.title"))}</h2><p>${escapeHtml(t("scenes.empty.body"))}</p>
              <button class="primary" type="button" data-action="generate-scenes">${escapeHtml(t("scenes.generate"))}</button>
            </div>`}
        </div>
      </div>
    </section>`;
}

function renderSceneEditor(item, scenes, outline) {
  const scene = item.scene || {};
  const index = scenes.findIndex((candidate) => candidate.scene_id === item.scene_id);
  const sections = outline?.outline?.sections || [];
  return `
    <div class="editor-panel" data-scene-id="${escapeHtml(item.scene_id)}">
      <div class="editor-heading">
        <div class="status-row">
          <h2>${escapeHtml(scene.title || t("scenes.scene_number", { number: index + 1 }))}</h2>
          ${badge(translateStatus(artifactStatus(item.summary)))}
        </div>
        <div class="inline-actions">
          <button class="icon-button compact" type="button" data-action="move-scene-up" title="${escapeHtml(t("scenes.move_up"))}" aria-label="${escapeHtml(t("scenes.move_up"))}" ${index <= 0 ? "disabled" : ""}>&uarr;</button>
          <button class="icon-button compact" type="button" data-action="move-scene-down" title="${escapeHtml(t("scenes.move_down"))}" aria-label="${escapeHtml(t("scenes.move_down"))}" ${index >= scenes.length - 1 ? "disabled" : ""}>&darr;</button>
          <button type="button" data-action="regenerate-scene">${escapeHtml(t("common.regenerate"))}</button>
          <button type="button" data-action="save-scene">${escapeHtml(t("common.save"))}</button>
          <button class="primary" type="button" data-action="approve-scene">${escapeHtml(t("common.approve"))}</button>
          <button class="danger" type="button" data-action="delete-scene" ${scenes.length <= 1 ? "disabled" : ""}>${escapeHtml(t("common.remove"))}</button>
        </div>
      </div>
      <div class="editor-body field-grid">
        <label>${escapeHtml(t("sources.field.title"))}
          <input id="scene-title" data-dirty="true" value="${escapeHtml(scene.title)}">
        </label>
        <label>${escapeHtml(t("scenes.outline_section"))}
          <select id="scene-section" data-dirty="true">
            ${sections.map((section) => `
              <option value="${escapeHtml(section.id)}" ${scene.section_id === section.id ? "selected" : ""}>${escapeHtml(section.title)}</option>`).join("")}
          </select>
        </label>
        <label class="full-span">${escapeHtml(t("scenes.narration_goal"))}
          <textarea id="scene-goal" data-dirty="true">${escapeHtml(scene.narration_goal)}</textarea>
        </label>
        <label class="full-span">${escapeHtml(t("scenes.visual_summary"))}
          <textarea id="scene-visual" data-dirty="true">${escapeHtml(scene.visual_summary)}</textarea>
        </label>
        <label>${escapeHtml(t("scenes.mood"))}
          <input id="scene-mood" data-dirty="true" value="${escapeHtml(scene.mood)}">
        </label>
        <label>${escapeHtml(t("scenes.target_duration"))}
          <input id="scene-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(scene.duration_sec_estimate)}">
        </label>
        <label>${escapeHtml(t("scenes.image_count"))}
          <input id="scene-images" type="number" min="1" data-dirty="true" value="${escapeHtml(scene.image_count)}">
        </label>
        <label>${escapeHtml(t("common.status"))}
          <input id="scene-status" data-dirty="true" value="${escapeHtml(scene.status || "planned")}">
        </label>
        <label class="full-span">${escapeHtml(t("scenes.fact_claims"))}
          <input id="scene-facts" data-dirty="true" value="${escapeHtml((scene.fact_claim_ids || []).join(", "))}">
        </label>
      </div>
    </div>`;
}

export function renderScripts(sceneList, scripts, selectedSceneId, revisions = []) {
  const selectedId = selectedSceneId || sceneList.scenes[0]?.scene_id;
  const selected = scripts.find((item) => item.scene_id === selectedId);
  const content = selected?.scene_script;
  const narration = content?.narration || "";
  const counts = countText(narration);
  return `
    <section class="view wide">
      ${viewHeader(t("scripts.title"), t("scripts.count", { ready: scripts.filter((item) => item.summary.available).length, total: sceneList.scenes.length }), `
        <button class="secondary" type="button" data-action="generate-missing-scripts">${escapeHtml(t("scripts.generate_missing"))}</button>
        <button class="secondary" type="button" data-action="regenerate-script" ${selectedId ? "" : "disabled"}>${escapeHtml(t("scripts.generate_selected"))}</button>
        <button type="button" data-action="save-script" ${selectedId ? "" : "disabled"}>${escapeHtml(t("common.save"))}</button>
        <button class="primary" type="button" data-action="approve-script" ${content ? "" : "disabled"}>${escapeHtml(t("common.approve"))}</button>
      `)}
      <div class="script-layout">
        <aside class="panel">
          <div class="scene-list">
            ${sceneList.scenes.map((scene, index) => {
              const script = scripts.find((item) => item.scene_id === scene.scene_id);
              return `
                <button class="scene-list-item ${selectedId === scene.scene_id ? "active" : ""}"
                        type="button" data-action="select-script-scene" data-scene-id="${escapeHtml(scene.scene_id)}">
                  <span class="scene-number">${escapeHtml(t("scenes.scene_number", { number: String(index + 1).padStart(2, "0") }))}</span>
                  <strong>${escapeHtml(scene.scene?.title || scene.scene_id)}</strong>
                  ${badge(translateStatus(artifactStatus(script?.summary)))}
                </button>`;
            }).join("")}
          </div>
        </aside>
        <div>
          ${selected ? `
            ${staleBanner(selected.summary)}
            <div class="metrics">
              ${metric(t("metric.words"), counts.words, "data-live-words")}
              ${metric(t("metric.characters"), counts.characters, "data-live-characters")}
              ${metric(t("metric.narration"), formatDuration(counts.durationSec), "data-live-duration")}
              ${metric(t("metric.revision"), shortHash(selected.summary.content_sha256))}
            </div>
            <div class="editor-panel">
              <div class="editor-heading">
                <div class="status-row">
                  <h2>${escapeHtml(sceneTitle(sceneList, selectedId))}</h2>
                  ${badge(translateStatus(artifactStatus(selected.summary)))}
                </div>
                <button type="button" data-action="load-script-history">${escapeHtml(t("view.history"))}</button>
              </div>
              <div class="editor-body field-grid">
                <label>${escapeHtml(t("sources.field.title"))}
                  <input id="script-title" data-dirty="true" value="${escapeHtml(content?.title || sceneTitle(sceneList, selectedId))}">
                </label>
                <label>${escapeHtml(t("common.status"))}
                  <input id="script-status" data-dirty="true" value="${escapeHtml(content?.status || "written")}">
                </label>
                <label>${escapeHtml(t("scripts.estimated_duration"))}
                  <input id="script-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(content?.estimated_duration_sec || counts.durationSec || 1)}">
                </label>
                <label class="full-span">${escapeHtml(t("scripts.narration"))}
                  <textarea id="script-narration" class="script-editor" data-dirty="true">${escapeHtml(narration)}</textarea>
                </label>
              </div>
            </div>
            ${renderArtifactVersions(revisions, selected.summary, "scene_script", selectedId)}
          ` : `<div class="panel empty-state"><h2>${escapeHtml(t("scripts.empty.title"))}</h2><p>${escapeHtml(t("scripts.empty.body"))}</p></div>`}
        </div>
      </div>
    </section>`;
}

export function renderFinal(finalScript, revisions = [], search = "") {
  const summary = finalScript.summary;
  const text = finalScript.final_script || "";
  const counts = countText(text);
  return `
    <section class="view wide">
      ${viewHeader(t("final.title"), t("final.subtitle"), `
        <button class="secondary" type="button" data-action="assemble-final">${escapeHtml(t("final.assemble"))}</button>
        <button type="button" data-action="save-final" ${text ? "" : "disabled"}>${escapeHtml(t("common.save"))}</button>
        <button class="primary" type="button" data-action="approve-final" ${text ? "" : "disabled"}>${escapeHtml(t("common.approve"))}</button>
        <button type="button" data-action="navigate" data-view="export">${escapeHtml(t("common.export"))}</button>
      `)}
      ${staleBanner(summary)}
      <div class="metrics">
        ${metric(t("metric.words"), counts.words, "data-live-words")}
        ${metric(t("metric.characters"), counts.characters, "data-live-characters")}
        ${metric(t("metric.narration"), formatDuration(counts.durationSec), "data-live-duration")}
        ${metric(t("metric.state"), translateStatus(artifactStatus(summary)))}
      </div>
      <div class="editor-panel">
        <div class="editor-heading">
          <div class="status-row">
            <h2>final_script.txt</h2>
            ${badge(translateStatus(artifactStatus(summary)))}
          </div>
          <div class="inline-actions">
            <input id="final-search" value="${escapeHtml(search)}" placeholder="${escapeHtml(t("final.search"))}">
            <button class="icon-button compact" type="button" data-action="search-final" title="${escapeHtml(t("final.find_next"))}" aria-label="${escapeHtml(t("final.find_next"))}">&#8595;</button>
          </div>
        </div>
        <div class="editor-body">
          ${text ? `<textarea id="final-editor" class="script-editor" data-dirty="true">${escapeHtml(text)}</textarea>` :
            `<div class="empty-state"><h2>${escapeHtml(t("final.empty.title"))}</h2><p>${escapeHtml(t("final.empty.body"))}</p><button class="primary" type="button" data-action="assemble-final">${escapeHtml(t("final.empty.action"))}</button></div>`}
        </div>
      </div>
      ${renderArtifactVersions(revisions, summary, "final_script", "final_script")}
    </section>`;
}

export function renderQuality(workspace) {
  const validation = workspace.validation_summary;
  const facts = workspace.fact_check_summary;
  const content = workspace.content_quality_summary || { available: false };
  const final = workspace.final_script.summary;
  return `
    <section class="view">
      ${viewHeader(t("quality.title"), t("quality.subtitle"), `
        <button type="button" data-action="validate-final" ${final.approved_revision_id ? "" : "disabled"}>${escapeHtml(t("quality.validate"))}</button>
        <button type="button" data-action="analyze-content-quality" ${final.approved_revision_id ? "" : "disabled"}>${escapeHtml(t("quality.analyze"))}</button>
        <button class="primary" type="button" data-action="fact-check-final" ${final.approved_revision_id ? "" : "disabled"}>${escapeHtml(t("quality.fact_check"))}</button>
      `)}
      <div class="panel">
        <div class="panel-heading">
          <h2>${escapeHtml(t("quality.validation"))}</h2>
          ${badge(translateStatus(qualityStatus(validation)))}
        </div>
        ${qualityDetails(validation)}
      </div>
      <div class="panel">
        <div class="panel-heading">
          <h2>${escapeHtml(t("quality.content"))}</h2>
          ${badge(translateStatus(qualityStatus(content)))}
        </div>
        ${contentQualityDetails(content)}
      </div>
      <div class="panel">
        <div class="panel-heading">
          <h2>${escapeHtml(t("quality.facts"))}</h2>
          ${badge(translateStatus(qualityStatus(facts)))}
        </div>
        ${qualityDetails(facts)}
      </div>
    </section>`;
}

function qualityStatus(summary) {
  if (!summary.available) return "NOT_GENERATED";
  if (summary.stale) return "STALE";
  return String(summary.status || "UNKNOWN").toUpperCase();
}

function qualityDetails(summary) {
  if (!summary.available) return `<div class="empty-state">${escapeHtml(t("quality.empty"))}</div>`;
  return `
    <div class="metrics" style="margin-top: 14px">
      ${Object.entries(summary.metrics || {}).slice(0, 4).map(([key, value]) => metric(key.replaceAll("_", " "), value)).join("")}
    </div>
    ${summary.stale ? `<div class="warning-banner">${escapeHtml(t("quality.stale_report"))}</div>` : ""}
    ${(summary.errors || []).length ? `<div class="error-banner">${summary.errors.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.warnings || []).length ? `<div class="warning-banner">${summary.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    <details class="technical-details"><summary>${escapeHtml(t("overview.technical_details"))}</summary><div class="timestamp">${escapeHtml(t("metric.revision"))} ${escapeHtml(summary.revision_id || "-")} / ${escapeHtml(formatLocalizedDate(summary.created_at || summary.timestamp))}</div></details>`;
}

export function renderHistory(workspace, history) {
  const targets = workspace.artifact_summaries;
  const activeKey = history?.targetKey || artifactKey(targets[0]);
  const revisions = history?.revisions || [];
  const selectedRevision = history?.right || revisions.at(-1)?.revision_id;
  const preview = history?.cleanupPreview;
  return `
    <section class="view wide history-view">
      ${viewHeader(t("history.title"), t("history.subtitle"), `
        <button type="button" data-action="preview-history-cleanup">${escapeHtml(t("history.cleanup.action"))}</button>
        <button type="button" data-action="load-history">${escapeHtml(t("prompt.history.refresh"))}</button>
      `)}
      <div class="info-banner">${escapeHtml(t("history.safety.intro"))}</div>
      ${preview ? renderHistoryCleanupPreview(preview) : ""}
      <div class="field-grid three">
        <label>${escapeHtml(t("history.artifact"))}
          <select id="history-target">
            ${targets.map((summary, index) => `
              <option value="${escapeHtml(artifactKey(summary))}" ${artifactKey(summary) === activeKey ? "selected" : ""}>
                ${escapeHtml(artifactFriendlyName(summary, targets, index))}
              </option>`).join("")}
          </select>
        </label>
        <label>${escapeHtml(t("history.left_revision"))}
          <select id="history-left">
            ${revisionOptions(revisions, history?.left)}
          </select>
        </label>
        <label>${escapeHtml(t("history.right_revision"))}
          <select id="history-right">
            ${revisionOptions(revisions, selectedRevision)}
          </select>
        </label>
      </div>
      <div class="toolbar" style="margin: 14px 0">
        <button type="button" data-action="compare-history">${escapeHtml(t("history.compare"))}</button>
        <button type="button" data-action="restore-history">${escapeHtml(t("history.restore"))}</button>
        <button type="button" data-action="show-history-revision">${escapeHtml(t("history.view_content"))}</button>
      </div>
      <div class="split-layout">
        <div class="panel">
          <div class="revision-list">
            ${revisions.length ? revisions.slice().reverse().map((revision) => renderHistoryRevision(revision, revisions, selectedRevision)).join("") : `<div class="empty-state">${escapeHtml(t("history.empty"))}</div>`}
          </div>
        </div>
        <div class="history-content-panel">
          ${history?.diff ? `<div class="panel-heading"><h2>${escapeHtml(t("history.diff"))}</h2></div><pre class="diff-view">${escapeHtml(history.diff)}</pre>` : ""}
          ${history?.content !== undefined ? `<div class="panel-heading"><h2>${escapeHtml(t("history.content"))}</h2></div><pre>${escapeHtml(typeof history.content === "string" ? history.content : JSON.stringify(history.content, null, 2))}</pre>` : ""}
          ${!history?.diff && history?.content === undefined ? `<div class="empty-state">${escapeHtml(t("history.select_help"))}</div>` : ""}
        </div>
      </div>
    </section>`;
}

function renderHistoryRevision(revision, revisions, selectedRevision) {
  const number = revisions.findIndex((item) => item.revision_id === revision.revision_id) + 1;
  const safety = revision.deletion_safety || { state: "UNKNOWN", dependencies: [] };
  const selected = revision.revision_id === selectedRevision;
  return `
    <article class="revision-item history-revision ${selected ? "selected" : ""} ${safety.hidden ? "is-hidden" : ""}">
      <button class="revision-select" type="button" data-action="select-history-revision" data-revision-id="${escapeHtml(revision.revision_id)}">
        <span><strong>${escapeHtml(t("prompt.history.revision", { number }))}</strong><span class="timestamp">${escapeHtml(formatLocalizedDate(revision.created_at))}</span></span>
        ${badge(t(`history.state.${safety.state}`), historySafetyClass(safety.state))}
      </button>
      <p>${escapeHtml(t(`history.state.${safety.state}.help`))}</p>
      ${(safety.dependencies || []).length ? `
        <div class="dependency-list"><strong>${escapeHtml(t("history.used_by"))}</strong><ul>${safety.dependencies.slice(0, 4).map((dependency) => `<li>${escapeHtml(t(`history.dependency.${dependency.kind}`))}</li>`).join("")}</ul></div>` : ""}
      <div class="inline-actions">
        ${safety.state === "SAFE_TO_DELETE" ? `<button class="danger" type="button" data-action="delete-history-revision" data-revision-id="${escapeHtml(revision.revision_id)}">${escapeHtml(t("history.delete.action"))}</button>` : `<button type="button" data-action="set-history-visibility" data-revision-id="${escapeHtml(revision.revision_id)}" data-hidden="${safety.hidden ? "false" : "true"}">${escapeHtml(t(safety.hidden ? "history.show" : "history.hide"))}</button>`}
        <span class="timestamp">${escapeHtml(formatBytes(Number(safety.estimated_bytes) || 0))}</span>
      </div>
      <details class="technical-details"><summary>${escapeHtml(t("overview.technical_details"))}</summary>
        <dl class="detail-list">
          <div><dt>${escapeHtml(t("prompt.history.raw_id"))}</dt><dd class="mono">${escapeHtml(revision.revision_id)}</dd></div>
          <div><dt>${escapeHtml(t("history.source"))}</dt><dd>${escapeHtml(localizeRevisionSource(revision.source))}</dd></div>
          <div><dt>${escapeHtml(t("common.status"))}</dt><dd>${escapeHtml(translateStatus(revision.status))}</dd></div>
          ${(safety.dependencies || []).map((dependency) => `<div><dt>${escapeHtml(t(`history.dependency.${dependency.kind}`))}</dt><dd>${escapeHtml(dependency.path || dependency.label)}</dd></div>`).join("")}
        </dl>
      </details>
    </article>`;
}

function renderHistoryCleanupPreview(preview) {
  return `
    <section class="panel cleanup-preview" aria-labelledby="history-cleanup-title">
      <div class="panel-heading"><div><span class="eyebrow">${escapeHtml(t("history.cleanup.preview"))}</span><h2 id="history-cleanup-title">${escapeHtml(t("history.cleanup.title"))}</h2></div></div>
      <div class="metrics">
        ${metric(t("history.cleanup.found"), preview.found_count)}
        ${metric(t("history.cleanup.protected"), preview.protected_count)}
        ${metric(t("history.cleanup.unused"), preview.unused_count)}
        ${metric(t("history.cleanup.reclaimed"), formatBytes(preview.estimated_reclaimed_bytes))}
      </div>
      <p>${escapeHtml(t(preview.unused_count ? "history.cleanup.confirm" : "history.cleanup.none"))}</p>
      <div class="toolbar">
        <button type="button" data-action="cancel-history-cleanup">${escapeHtml(t("common.cancel"))}</button>
        <button class="danger" type="button" data-action="execute-history-cleanup" ${preview.unused_count ? "" : "disabled"}>${escapeHtml(t("history.cleanup.delete", { count: preview.unused_count }))}</button>
      </div>
    </section>`;
}

export function renderJobs(jobs, log = null) {
  return `
    <section class="view wide">
      ${viewHeader(t("jobs.title"), t("jobs.count", { count: jobs.length }), `
        <button type="button" data-action="refresh-jobs">${escapeHtml(t("jobs.refresh"))}</button>
      `)}
      <div class="job-list">
        ${jobs.length ? jobs.map((job) => renderJob(job)).join("") : `<div class="panel empty-state">${escapeHtml(t("jobs.empty"))}</div>`}
      </div>
      ${log ? `
        <div class="editor-panel" style="margin-top: 16px">
          <div class="editor-heading">
            <h2>${escapeHtml(log.job_id)}</h2>
          </div>
          <pre>${escapeHtml(log.log || t("jobs.log.empty"))}</pre>
        </div>` : ""}
    </section>`;
}

function renderJob(job) {
  const cancellable = ["QUEUED", "RUNNING", "CANCEL_REQUESTED"].includes(job.status);
  const error = job.error?.message;
  const target = job.target_artifact || {};
  const targetLabel = target.item_id
    ? `${target.kind}:${target.item_id}`
    : target.kind || "-";
  const resultRevisions = job.result_revision_ids || [];
  return `
    <article class="job-item">
      <div>
        <strong>${escapeHtml(localizeJobOperation(job.operation))}</strong>
        <div class="mono">${escapeHtml(job.job_id)}</div>
        <div class="timestamp">${escapeHtml(t("jobs.target"))} ${escapeHtml(targetLabel)}</div>
        ${error ? `<div class="error-banner">${escapeHtml(error)}</div>` : ""}
      </div>
      <div>
        <div>${escapeHtml(localizeJobStage(job.current_stage))}</div>
        <div class="progress-track"><span style="width: ${Number(job.progress) || 0}%"></span></div>
        <div class="timestamp">${Number(job.progress) || 0}% / ${escapeHtml(t("jobs.started"))} ${formatLocalizedDate(job.started_at || job.requested_at)}</div>
      </div>
      <div>
        ${badge(translateStatus(job.status), statusClass(job.status))}
        <div class="timestamp">${formatDuration(jobDuration(job))}</div>
        <div class="timestamp">${escapeHtml(t("jobs.retries"))} ${Number(job.retry_count) || 0}</div>
      </div>
      <div class="job-result">
        <div class="timestamp">${escapeHtml(resultRevisions.length ? t("jobs.results", { count: resultRevisions.length }) : t("jobs.results.empty"))}</div>
        ${resultRevisions.length ? `<div class="mono">${escapeHtml(resultRevisions.join(", "))}</div>` : ""}
        <div class="inline-actions">
          <button type="button" data-action="show-job-log" data-job-id="${escapeHtml(job.job_id)}">${escapeHtml(t("jobs.log"))}</button>
          <button type="button" data-action="cancel-job" data-job-id="${escapeHtml(job.job_id)}" ${cancellable ? "" : "disabled"}>${escapeHtml(t("common.cancel"))}</button>
        </div>
      </div>
    </article>`;
}

export function renderExport(data, sceneList) {
  const readiness = data.readiness;
  const blockers = readiness.blockers || [];
  const warningBlockers = blockers.filter((item) => item.severity === "warning");
  const hardBlockers = blockers.filter((item) => item.severity === "error");
  const assets = data.assets;
  const exports = data.exports;
  const rendering = data.rendering || {};
  const current = rendering.current_video_revision;
  const youtube = assets.youtube_metadata || {};
  const checksReady = readiness.checks.filter((check) => check.status === "READY").length;
  const videoUrl = `/api/topics/${encodeURIComponent(rendering.topic || readiness.topic_id)}/render/video/content`;
  return `
    <section class="view wide deliver-view">
      ${viewHeader(t("deliver.title"), t("deliver.subtitle"), `
        <button type="button" data-action="go-new-render">${escapeHtml(t("deliver.new_render"))}</button>
        <button class="primary" type="button" data-action="create-export" ${readiness.status === "NOT_READY" ? "disabled" : ""}>${escapeHtml(t("deliver.export_package"))}</button>
      `)}
      ${current ? `
        <article class="final-video-card" aria-labelledby="final-video-title">
          <div class="final-video-heading">
            <div><span class="eyebrow">${escapeHtml(t("deliver.final_label"))}</span><h2 id="final-video-title">final_video.mp4</h2><p>${escapeHtml(t("deliver.validated_help"))}</p></div>
            ${badge(translateStatus(current.validation_state), statusClass(current.validation_state))}
          </div>
          <video id="final-video-preview" class="render-preview" controls preload="metadata" src="${videoUrl}" aria-label="${escapeHtml(t("deliver.preview_label"))}"></video>
          <div class="metrics compact-metrics final-video-metrics">
            ${metric(t("deliver.metric.duration"), formatDuration(current.duration_sec))}
            ${metric(t("deliver.metric.resolution"), `${current.width} × ${current.height}`)}
            ${metric(t("deliver.metric.size"), formatBytes(current.output_size_bytes))}
            ${metric(t("deliver.metric.created"), formatLocalizedDate(current.created_at))}
          </div>
          <div class="final-video-actions">
            <button class="primary" type="button" data-action="play-final-video">${escapeHtml(t("deliver.play"))}</button>
            <button type="button" data-action="open-final-video">${escapeHtml(t("deliver.open_file"))}</button>
            <button type="button" data-action="open-final-video-folder">${escapeHtml(t("deliver.open_folder"))}</button>
            <button type="button" data-action="create-export" ${readiness.status === "NOT_READY" ? "disabled" : ""}>${escapeHtml(t("deliver.export_package"))}</button>
            <button type="button" data-action="go-new-render">${escapeHtml(t("deliver.new_render"))}</button>
          </div>
        </article>` : renderNoFinalVideo(rendering)}
      <div class="deliver-summary-grid">
        <section class="panel readiness-summary">
          <div class="panel-heading"><div><span class="eyebrow">${escapeHtml(t("deliver.readiness.label"))}</span><h2>${escapeHtml(t("deliver.readiness.title"))}</h2></div>${badge(translateStatus(readiness.status), statusClass(readiness.status))}</div>
          <p>${escapeHtml(t("deliver.readiness.count", { ready: checksReady, total: readiness.checks.length }))}</p>
          <div class="check-list compact-checks">
            ${readiness.checks.map((check) => `
              <div class="check-item">
                <strong>${escapeHtml(t(`deliver.check.${check.key}`))}</strong>
                <span>${escapeHtml(t(`deliver.category.${String(check.category).toLowerCase()}`))}</span>
                ${badge(translateStatus(check.status), statusClass(check.status))}
              </div>`).join("")}
          </div>
        </section>
        <section class="panel export-package-summary">
          <div class="panel-heading"><div><span class="eyebrow">${escapeHtml(t("deliver.package.label"))}</span><h2>${escapeHtml(t("deliver.package.title"))}</h2></div>${badge(exports.exports.length)}</div>
          <p>${escapeHtml(t("deliver.package.help"))}</p>
          <div class="revision-list">
            ${exports.exports.length ? exports.exports.map((item) => `
              <button type="button" class="revision-item" data-action="show-export" data-export-id="${escapeHtml(item.export_id)}">
                <strong>${escapeHtml(item.export_id)}</strong>
                <span>${badge(translateStatus(item.publish_readiness_status), statusClass(item.publish_readiness_status))}</span>
                <span class="timestamp">${formatLocalizedDate(item.created_at)} / ${escapeHtml(t("deliver.files_count", { count: item.included_file_count }))}</span>
              </button>`).join("") : `<div class="empty-state compact-empty">${escapeHtml(t("deliver.no_exports"))}</div>`}
          </div>
          ${data.selectedExport ? `<div class="info-banner"><strong>${escapeHtml(data.selectedExport.export_id)}</strong><br>${escapeHtml(t("deliver.package_created"))}</div>` : ""}
          <div class="inline-actions"><button type="button" data-action="open-known-folder" data-folder="exports">${escapeHtml(t("deliver.open_exports_folder"))}</button></div>
        </section>
      </div>
      ${warningBlockers.length && !hardBlockers.length ? `
        <section class="panel warning-approval-card">
          <div class="panel-heading"><h2>${escapeHtml(t("deliver.warning.title"))}</h2>${badge(warningBlockers.length)}</div>
          <p>${escapeHtml(t("deliver.warning.help"))}</p>
          <div class="field-grid">
            <label>${escapeHtml(t("deliver.warning.operator"))}<input id="export-override-operator" autocomplete="username"></label>
            <label class="full-span">${escapeHtml(t("deliver.warning.reason"))}<textarea id="export-override-reason" rows="3"></textarea></label>
          </div>
        </section>` : ""}
      <details class="panel deliver-advanced">
        <summary>${escapeHtml(t("deliver.advanced.title"))}</summary>
        <p class="muted">${escapeHtml(t("deliver.advanced.help"))}</p>
        <div class="split-layout">
          <section class="settings-section">
            <div class="panel-heading"><h2>${escapeHtml(t("deliver.assets.title"))}</h2></div>
            <div class="field-grid three" style="margin-top: 14px">
              <label>${escapeHtml(t("deliver.assets.type"))}
                <select id="asset-kind">
                  ${["scene_image", "scene_audio", "final_voiceover", "background_music", "thumbnail", "subtitle"].map((kind) => `<option value="${kind}">${escapeHtml(t(`deliver.asset.kind.${kind}`))}</option>`).join("")}
                </select>
              </label>
              <label>${escapeHtml(t("deliver.assets.scene"))}
                <select id="asset-scene">
                  <option value="">${escapeHtml(t("deliver.assets.no_scene"))}</option>
                  ${sceneList.scenes.map((scene) => `
                    <option value="${escapeHtml(scene.scene_id)}">${escapeHtml(scene.scene_id)} / ${escapeHtml(scene.scene?.title || "")}</option>`).join("")}
                </select>
              </label>
              <label>${escapeHtml(t("deliver.assets.file"))}
                <input id="asset-file" type="file">
              </label>
            </div>
            <div class="toolbar" style="margin-top: 12px">
              <button type="button" data-action="upload-asset">${escapeHtml(t("deliver.assets.import"))}</button>
            </div>
            <div class="asset-list" style="margin-top: 14px">
              ${assets.assets.length ? assets.assets.map((asset) => renderAsset(asset, assets.topic_id)).join("") : `<div class="muted">${escapeHtml(t("deliver.assets.empty"))}</div>`}
            </div>
          </section>
        <aside>
          <section class="settings-section">
            <div class="panel-heading">
              <h2>${escapeHtml(t("deliver.metadata.title"))}</h2>
              <button type="button" data-action="save-youtube-metadata">${escapeHtml(t("common.save"))}</button>
            </div>
            <div class="field-grid" style="margin-top: 12px">
              <label class="full-span">${escapeHtml(t("deliver.metadata.video_title"))}
                <input id="youtube-title" data-dirty="true" value="${escapeHtml(youtube.title)}">
              </label>
              <label class="full-span">${escapeHtml(t("deliver.metadata.description"))}
                <textarea id="youtube-description" data-dirty="true">${escapeHtml(youtube.description)}</textarea>
              </label>
              <label class="full-span">${escapeHtml(t("deliver.metadata.tags"))}
                <input id="youtube-tags" data-dirty="true" value="${escapeHtml((youtube.tags || []).join(", "))}">
              </label>
            </div>
          </section>
          <section class="settings-section">
            <div class="panel-heading">
              <h2>${escapeHtml(t("deliver.music.heading"))}</h2>
              <button type="button" data-action="save-music-metadata">${escapeHtml(t("common.save"))}</button>
            </div>
            ${musicFields(assets.background_music || {})}
          </section>
        </aside>
      </div>
      </details>
    </section>`;
}

function localizeJobOperation(value) {
  const translated = t(`jobs.operation.${value}`);
  return translated.startsWith("⟦") ? String(value || "—").replaceAll("_", " ") : translated;
}

function localizeJobStage(value) {
  const translated = t(`jobs.stage.${value}`);
  return translated.startsWith("⟦") ? String(value || "—").replaceAll("_", " ") : translated;
}

function renderNoFinalVideo(rendering) {
  const readiness = rendering.readiness || {};
  const reason = !readiness.plan_ready
    ? t("deliver.empty.plan")
    : !readiness.tools_ready
      ? t("deliver.empty.tools")
      : t("deliver.empty.render");
  return `
    <section class="final-video-empty" aria-labelledby="final-video-empty-title">
      <span class="empty-video-icon" aria-hidden="true">▶</span>
      <div><span class="eyebrow">${escapeHtml(t("deliver.final_label"))}</span><h2 id="final-video-empty-title">${escapeHtml(t("deliver.empty.title"))}</h2><p>${escapeHtml(reason)}</p></div>
      <button class="primary" type="button" data-action="go-new-render">${escapeHtml(t("deliver.empty.action"))}</button>
    </section>`;
}

function renderAsset(asset, topicId) {
  const image = ["scene_image", "thumbnail"].includes(asset.kind);
  const duration = Number(asset.media?.duration_sec);
  const mediaStatus = Number.isFinite(duration) && duration > 0
    ? `${t("deliver.assets.readable")} / ${formatDuration(duration)}`
    : asset.readable ? t("deliver.assets.readable") : t("deliver.assets.unreadable");
  return `
    <div class="asset-item">
      <div class="asset-preview">
        ${image ? `<img src="/api/topics/${encodeURIComponent(topicId)}/assets/${encodeURIComponent(asset.asset_id)}/content" alt="">` : escapeHtml(asset.extension)}
      </div>
      <div>
        <strong>${escapeHtml(asset.original_name)}</strong>
        <div class="muted">${escapeHtml(t(`deliver.asset.kind.${asset.kind}`))}${asset.scene_id ? ` / ${escapeHtml(asset.scene_id)}` : ""}</div>
        <div class="timestamp">${formatBytes(asset.size_bytes)} / ${shortHash(asset.content_sha256)}</div>
        <div class="timestamp">${escapeHtml(mediaStatus)}</div>
      </div>
      <button class="icon-button compact" type="button" data-action="delete-asset" data-asset-id="${escapeHtml(asset.asset_id)}" title="${escapeHtml(t("deliver.assets.delete"))}" aria-label="${escapeHtml(t("deliver.assets.delete"))}">&times;</button>
    </div>`;
}

function musicFields(music) {
  return `
    <div class="field-grid" style="margin-top: 12px">
      ${["title", "artist", "license", "source_url", "notes"].map((field) => `
        <label class="full-span">${escapeHtml(t(`deliver.music.${field}`))}
          <input id="music-${field.replaceAll("_", "-")}" data-dirty="true" value="${escapeHtml(music[field] || "")}">
        </label>`).join("")}
    </div>`;
}

export function renderSettings(settings) {
  const quality = settings.quality || {};
  const tts = settings.tts || {};
  return `
    <section class="view">
      ${viewHeader(t("project_settings.title"), t("project_settings.subtitle"), `
        <button class="primary" type="button" data-action="save-project-settings">${escapeHtml(t("project_settings.save"))}</button>
      `)}
      ${settings.privacy_migration_required ? `<div class="error-banner"><strong>${escapeHtml(t("project_settings.privacy_blocked"))}</strong> ${escapeHtml(t("project_settings.privacy_remedy"))}</div>` : ""}
      <div class="settings-section field-grid three">
        <label>${escapeHtml(t("project_settings.language"))}
          <input id="project-setting-language" data-dirty="true" value="${escapeHtml(settings.language)}">
        </label>
        <label>${escapeHtml(t("project_settings.channel_style"))}
          <input id="project-setting-style" data-dirty="true" value="${escapeHtml(settings.style)}">
        </label>
        <label>${escapeHtml(t("project_settings.tone"))}
          <input id="project-setting-tone" data-dirty="true" value="${escapeHtml(settings.tone)}">
        </label>
        <label>${escapeHtml(t("project_settings.duration"))}
          <input id="project-setting-duration" data-dirty="true" type="number" min="1" max="360" value="${escapeHtml(Math.round(settings.target_duration_sec / 60))}">
        </label>
        <label>${escapeHtml(t("project_settings.text_provider"))}
          <select id="project-setting-provider" data-dirty="true">
            ${["mock", "local_http", "remote_http", "openai"].map((value) => `<option value="${value}" ${settings.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select>
        </label>
        <label>${escapeHtml(t("project_settings.model"))}
          <input id="project-setting-model" data-dirty="true" value="${escapeHtml(settings.model)}">
        </label>
        <label class="full-span">${escapeHtml(t("project_settings.endpoint"))}
          <input id="project-setting-endpoint" data-dirty="true" value="${escapeHtml(settings.endpoint)}">
        </label>
        <label class="full-span"><input id="project-setting-remote-consent" data-dirty="true" type="checkbox" ${settings.remote_consent ? "checked" : ""} ${["remote_http", "openai"].includes(settings.provider) ? "" : "disabled"}> ${escapeHtml(t("project_settings.remote_consent"))} <strong id="project-remote-host-preview">${escapeHtml(settings.remote_consent_host || t("project_settings.host_in_endpoint"))}</strong>.</label>
        <label>${escapeHtml(t("project_settings.timeout"))}
          <input id="project-setting-timeout" data-dirty="true" type="number" min="1" max="3600" value="${escapeHtml(settings.timeout_sec)}">
        </label>
        <label>${escapeHtml(t("project_settings.retries"))}
          <input id="project-setting-retries" data-dirty="true" type="number" min="0" max="10" value="${escapeHtml(settings.retry_count)}">
        </label>
        <label>${escapeHtml(t("project_settings.temperature"))}
          <input id="project-setting-temperature" data-dirty="true" type="number" min="0" max="2" step="0.1" value="${escapeHtml(settings.temperature)}">
        </label>
        <label>${escapeHtml(t("project_settings.scene_mode"))}
          <select id="project-setting-scene-mode" data-dirty="true">
            ${["auto", "fixed"].map((value) => `<option value="${value}" ${settings.scene_mode === value ? "selected" : ""}>${escapeHtml(t(`project_settings.scene_mode.${value}`))}</option>`).join("")}
          </select>
        </label>
        <label>${escapeHtml(t("project_settings.fixed_scenes"))}
          <input id="project-setting-fixed-scenes" data-dirty="true" type="number" min="1" max="500" value="${escapeHtml(settings.fixed_scene_count || 1)}" ${settings.scene_mode === "fixed" ? "" : "disabled"}>
        </label>
        <label>${escapeHtml(t("project_settings.max_scenes"))}
          <input id="project-setting-max-scenes" data-dirty="true" type="number" min="1" max="500" value="${escapeHtml(settings.max_scenes)}">
        </label>
      </div>
      <div class="settings-section">
        <h2>${escapeHtml(t("project_settings.tts.title"))}</h2>
        <div class="field-grid three">
          <label>${escapeHtml(t("project_settings.provider"))}<select id="project-tts-provider" data-dirty="true">
            ${["mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${tts.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select></label>
          <label>${escapeHtml(t("project_settings.model"))}<input id="project-tts-model" data-dirty="true" value="${escapeHtml(tts.model)}"></label>
          <label>${escapeHtml(t("project_settings.tts.voice_id"))}<input id="project-tts-voice" data-dirty="true" value="${escapeHtml(tts.voice)}"></label>
          <label>${escapeHtml(t("project_settings.tts.voice_name"))}<input id="project-tts-voice-name" data-dirty="true" value="${escapeHtml(tts.voice_name)}"></label>
          <label>${escapeHtml(t("project_settings.language"))}<input id="project-tts-language" data-dirty="true" value="${escapeHtml(tts.language)}"></label>
          <label>${escapeHtml(t("project_settings.tts.provider_output"))}<input id="project-tts-output-format" data-dirty="true" value="${escapeHtml(tts.output_format)}"></label>
          <label>${escapeHtml(t("project_settings.tts.sample_rate"))}<input id="project-tts-sample-rate" data-dirty="true" type="number" min="8000" max="192000" value="${escapeHtml(tts.sample_rate_hz)}"></label>
          <label>${escapeHtml(t("project_settings.tts.channels"))}<select id="project-tts-channels" data-dirty="true"><option value="1" ${tts.channels === 1 ? "selected" : ""}>${escapeHtml(t("audio.mono"))}</option><option value="2" ${tts.channels === 2 ? "selected" : ""}>${escapeHtml(t("audio.stereo"))}</option></select></label>
          <label>${escapeHtml(t("project_settings.tts.final_format"))}<select id="project-tts-final-format" data-dirty="true"><option value="aac" ${tts.final_format === "aac" ? "selected" : ""}>AAC</option><option value="wav" ${tts.final_format === "wav" ? "selected" : ""}>WAV</option></select></label>
          <label>${escapeHtml(t("project_settings.tts.bitrate"))}<input id="project-tts-bitrate" data-dirty="true" type="number" min="64" max="512" value="${escapeHtml(tts.bitrate_kbps)}"></label>
        </div>
      </div>
      <div class="settings-section">
        <h2>${escapeHtml(t("project_settings.quality.title"))}</h2>
        <div class="field-grid three">
          <label>${escapeHtml(t("project_settings.quality.audience"))}<input id="quality-target-audience" data-dirty="true" value="${escapeHtml(quality.target_audience)}"></label>
          <label>${escapeHtml(t("project_settings.quality.style"))}
            <select id="quality-style-preset" data-dirty="true">
              ${["science_documentary", "noir_narrative", "educational_explainer", "custom"].map((value) => `<option value="${value}" ${quality.style_preset === value ? "selected" : ""}>${escapeHtml(t(`project_settings.quality.style.${value}`))}</option>`).join("")}
            </select>
          </label>
          <label>${escapeHtml(t("project_settings.quality.pacing"))}
            <select id="quality-pacing" data-dirty="true">
              ${["slow", "balanced", "fast"].map((value) => `<option value="${value}" ${quality.pacing === value ? "selected" : ""}>${escapeHtml(t(`project_settings.quality.pacing.${value}`))}</option>`).join("")}
            </select>
          </label>
          <label>${escapeHtml(t("project_settings.quality.wpm"))}<input id="quality-wpm" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.words_per_minute)}"></label>
          <label>${escapeHtml(t("project_settings.quality.min_scene_words"))}<input id="quality-min-scene-words" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.min_scene_words)}"></label>
          <label>${escapeHtml(t("project_settings.quality.max_scene_words"))}<input id="quality-max-scene-words" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_scene_words)}"></label>
          <label>${escapeHtml(t("project_settings.quality.duration_tolerance"))}<input id="quality-duration-tolerance" data-dirty="true" type="number" min="0" max="1" step="0.05" value="${escapeHtml(quality.duration_tolerance_ratio)}"></label>
          <label>${escapeHtml(t("project_settings.quality.sentence_limit"))}<input id="quality-repeated-sentences" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_repeated_sentence_occurrences)}"></label>
          <label>${escapeHtml(t("project_settings.quality.ngram_size"))}<input id="quality-ngram-size" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.repeated_ngram_size)}"></label>
          <label>${escapeHtml(t("project_settings.quality.ngram_limit"))}<input id="quality-ngram-occurrences" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_repeated_ngram_occurrences)}"></label>
          <label>${escapeHtml(t("project_settings.quality.factual_density"))}<input id="quality-factual-density" data-dirty="true" type="number" min="0" step="0.1" value="${escapeHtml(quality.min_factual_claims_per_100_words)}"></label>
          <label><input id="quality-require-hook" data-dirty="true" type="checkbox" ${quality.require_hook ? "checked" : ""}> ${escapeHtml(t("project_settings.quality.require_hook"))}</label>
          <label><input id="quality-require-transitions" data-dirty="true" type="checkbox" ${quality.require_transitions ? "checked" : ""}> ${escapeHtml(t("project_settings.quality.require_transitions"))}</label>
          <label><input id="quality-require-conclusion" data-dirty="true" type="checkbox" ${quality.require_conclusion ? "checked" : ""}> ${escapeHtml(t("project_settings.quality.require_conclusion"))}</label>
          <label><input id="quality-require-cta" data-dirty="true" type="checkbox" ${quality.require_cta ? "checked" : ""}> ${escapeHtml(t("project_settings.quality.require_cta"))}</label>
          <label class="full-span">${escapeHtml(t("project_settings.quality.prohibited_filler"))}
            <textarea id="quality-prohibited-filler" data-dirty="true" rows="5">${escapeHtml((quality.prohibited_filler || []).join("\n"))}</textarea>
          </label>
        </div>
      </div>
      <div class="info-banner">${escapeHtml(t("project_settings.secrets"))} ${escapeHtml(t("project_settings.summary", { mode: t(`project_settings.scene_mode.${settings.scene_mode}`), count: settings.max_scenes }))}</div>
    </section>`;
}

export function renderAudio(audio, preview = null) {
  const profile = audio.profile || {};
  const diagnostics = audio.provider_diagnostics || {};
  const entries = audio.pronunciation || [];
  const scenes = audio.scenes || [];
  const selectedCount = scenes.filter((scene) => scene.selection?.draft_revision_id).length;
  return `
    <section class="view wide">
      ${viewHeader(t("audio.title"), t("audio.draft_count", { count: selectedCount }), `
        <button type="button" data-action="generate-missing-audio">${escapeHtml(t("audio.generate_missing"))}</button>
        <button type="button" data-action="generate-selected-audio">${escapeHtml(t("audio.generate_selected"))}</button>
        <button type="button" data-action="regenerate-selected-audio">${escapeHtml(t("audio.regenerate_selected"))}</button>
        <button class="primary" type="button" data-action="build-audio-manifest">${escapeHtml(t("audio.build_manifest"))}</button>
      `)}
      ${audio.final_script_approved ? "" : `<div class="warning-banner">${escapeHtml(t("audio.approve_script_first"))}</div>`}
      <div class="settings-section">
        <div class="panel-heading"><h2>${escapeHtml(t("audio.profile.title"))}</h2><button type="button" data-action="save-audio-profile">${escapeHtml(t("audio.profile.save"))}</button></div>
        <div class="field-grid three">
          <label>${escapeHtml(t("audio.provider"))}<select id="audio-provider">
            ${["mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${profile.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select></label>
          <label>${escapeHtml(t("audio.model"))}<input id="audio-model" value="${escapeHtml(profile.model || "")}"></label>
          <label>${escapeHtml(t("audio.voice_id"))}<input id="audio-voice" value="${escapeHtml(profile.voice_id || "")}"></label>
          <label>${escapeHtml(t("audio.voice_name"))}<input id="audio-voice-name" value="${escapeHtml(profile.voice_name || "")}"></label>
          <label>${escapeHtml(t("audio.language"))}<input id="audio-language" value="${escapeHtml(profile.language || "")}"></label>
          <label>${escapeHtml(t("audio.output_format"))}<input id="audio-output-format" value="${escapeHtml(profile.output_format || "")}"></label>
          <label>${escapeHtml(t("audio.sample_rate"))}<input id="audio-sample-rate" type="number" value="${escapeHtml(profile.sample_rate_hz)}"></label>
          <label>${escapeHtml(t("audio.channels"))}<select id="audio-channels"><option value="1" ${profile.channels === 1 ? "selected" : ""}>${escapeHtml(t("audio.mono"))}</option><option value="2" ${profile.channels === 2 ? "selected" : ""}>${escapeHtml(t("audio.stereo"))}</option></select></label>
          <label>${escapeHtml(t("audio.speed"))}<input id="audio-speed" type="number" min="0.5" max="2" step="0.05" value="${escapeHtml(profile.speed)}"></label>
          <label>${escapeHtml(t("audio.stability"))}<input id="audio-stability" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.stability)}"></label>
          <label>${escapeHtml(t("audio.similarity"))}<input id="audio-similarity" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.similarity_boost)}"></label>
          <label>${escapeHtml(t("audio.style"))}<input id="audio-style" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.style)}"></label>
          <label>${escapeHtml(t("audio.loudness"))}<input id="audio-loudness" type="number" min="-30" max="-8" step="0.5" value="${escapeHtml(profile.loudness_target_lufs)}"></label>
          <label>${escapeHtml(t("audio.true_peak"))}<input id="audio-true-peak" type="number" min="-6" max="-0.1" step="0.1" value="${escapeHtml(profile.true_peak_dbfs)}"></label>
          <label><input id="audio-speaker-boost" type="checkbox" ${profile.speaker_boost ? "checked" : ""}> ${escapeHtml(t("audio.speaker_boost"))}</label>
          <label><input id="audio-normalize" type="checkbox" ${profile.normalize_loudness ? "checked" : ""}> ${escapeHtml(t("audio.normalize"))}</label>
          <label><input id="audio-trim" type="checkbox" ${profile.trim_silence ? "checked" : ""}> ${escapeHtml(t("audio.trim"))}</label>
        </div>
        <div class="${diagnostics.ready ? "info-banner" : "warning-banner"}">
          ${escapeHtml(t("audio.diagnostics", { provider: diagnostics.provider, model: diagnostics.model, voice: diagnostics.voice }))}<br>
          ${escapeHtml(t(diagnostics.ready ? "audio.provider_ready" : "audio.provider_not_ready"))}
          ${diagnostics.endpoint ? `<br>${escapeHtml(t("audio.fixed_endpoint"))}: ${escapeHtml(diagnostics.endpoint)}` : ""}
        </div>
      </div>
      <div class="settings-section">
        <div class="panel-heading"><h2>${escapeHtml(t("audio.pronunciation.title"))}</h2><div class="toolbar"><button type="button" data-action="add-pronunciation">${escapeHtml(t("audio.pronunciation.add"))}</button><button type="button" data-action="save-pronunciation">${escapeHtml(t("audio.pronunciation.save"))}</button></div></div>
        <div class="audio-pronunciation-list">
          ${entries.length ? entries.map((entry, index) => `
            <div class="audio-pronunciation-row" data-pronunciation-index="${index}">
              <input data-pron-field="entry_id" aria-label="${escapeHtml(t("audio.pronunciation.id"))}" value="${escapeHtml(entry.entry_id)}">
              <input data-pron-field="term" aria-label="${escapeHtml(t("audio.pronunciation.term"))}" value="${escapeHtml(entry.term)}">
              <input data-pron-field="replacement" aria-label="${escapeHtml(t("audio.pronunciation.replacement"))}" value="${escapeHtml(entry.replacement)}">
              <input data-pron-field="provider_alias" aria-label="${escapeHtml(t("audio.pronunciation.alias"))}" value="${escapeHtml(entry.provider_alias || "")}">
              <input data-pron-field="language" aria-label="${escapeHtml(t("audio.language"))}" value="${escapeHtml(entry.language)}">
              <input data-pron-field="notes" aria-label="${escapeHtml(t("audio.pronunciation.notes"))}" value="${escapeHtml(entry.notes || "")}">
              <label><input data-pron-field="enabled" type="checkbox" ${entry.enabled ? "checked" : ""}> ${escapeHtml(t("audio.pronunciation.on"))}</label>
              <button class="icon-button compact" type="button" data-action="remove-pronunciation" data-index="${index}" aria-label="${escapeHtml(t("audio.pronunciation.remove"))}">&times;</button>
            </div>`).join("") : `<div class="muted">${escapeHtml(t("audio.pronunciation.empty"))}</div>`}
        </div>
        <div class="field-grid" style="margin-top: 12px">
          <label>${escapeHtml(t("audio.pronunciation.preview_fragment"))}<input id="pronunciation-preview-text" value="${escapeHtml(preview?.text || "")}"></label>
          <label>${escapeHtml(t("audio.pronunciation.effective"))}<input readonly value="${escapeHtml(preview?.effective_text || "")}"></label>
        </div>
        <button type="button" data-action="preview-pronunciation">${escapeHtml(t("audio.pronunciation.preview"))}</button>
      </div>
      <div class="settings-section">
        <h2>${escapeHtml(t("audio.scenes.title"))}</h2>
        <div class="audio-scene-list">
          ${scenes.length ? scenes.map(audioSceneCard).join("") : `<div class="empty-state">${escapeHtml(t("audio.scenes.empty"))}</div>`}
        </div>
      </div>
      ${audio.manifest ? `
        <div class="settings-section">
          <div class="panel-heading"><h2>${escapeHtml(t("audio.manifest.title"))}</h2>${badge(audio.manifest.output_format)}</div>
          <div class="metrics">${metric(t("audio.manifest.segments"), audio.manifest.segments.length)}${metric(t("deliver.metric.duration"), formatDuration(audio.manifest.total_duration_sec))}${metric(t("audio.sample_rate"), audio.manifest.sample_rate_hz)}${metric(t("audio.channels"), audio.manifest.channels)}</div>
          <audio controls preload="metadata" src="/api/topics/${encodeURIComponent(audio.topic)}/audio/final/content"></audio>
        </div>` : ""}
    </section>`;
}

function audioSceneCard(scene) {
  const revision = scene.current_revision;
  const validation = scene.validation;
  const selection = scene.selection || {};
  const approved = selection.approved_revision_id === revision?.audio_revision_id;
  return `
    <article class="audio-scene-card">
      <div class="panel-heading">
        <div><label><input class="audio-scene-select" type="checkbox" value="${escapeHtml(scene.scene_id)}"> <strong>${escapeHtml(scene.title)}</strong></label><div class="timestamp mono">${escapeHtml(scene.scene_id)}</div></div>
        <div class="status-row">${badge(translateStatus(approved ? "APPROVED" : (revision?.state || "NOT_GENERATED")), statusClass(approved ? "APPROVED" : (revision?.state || "NOT_GENERATED")))}${scene.stale ? badge(translateStatus("STALE"), "stale") : ""}${validation ? badge(translateStatus(validation.status), statusClass(validation.status)) : ""}</div>
      </div>
      <p>${escapeHtml(scene.text || t("audio.scene.no_narration"))}</p>
      ${revision ? `
        <audio controls preload="metadata" src="/api/topics/${encodeURIComponent(revision.topic)}/audio/revisions/${encodeURIComponent(revision.audio_revision_id)}/content"></audio>
        <div class="metrics">${metric(t("deliver.metric.duration"), formatDuration(revision.duration_sec))}${metric(t("audio.format"), revision.audio_format)}${metric(t("audio.sample_rate"), revision.sample_rate_hz)}${metric(t("audio.characters"), revision.cost_metadata?.character_cost)}${metric(t("audio.estimated_cost"), revision.cost_metadata?.estimated_cost_usd == null ? "-" : `$${revision.cost_metadata.estimated_cost_usd}`)}</div>
        ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        ${validation?.errors?.length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}` : `<div class="muted">${escapeHtml(t("audio.scene.no_revision"))}</div>`}
      <div class="inline-actions">
        <input id="audio-file-${escapeHtml(scene.scene_id)}" type="file" accept="audio/*,.wav,.mp3,.aac,.m4a,.flac,.opus">
        <button type="button" data-action="replace-scene-audio" data-scene-id="${escapeHtml(scene.scene_id)}">${escapeHtml(t("audio.scene.import"))}</button>
        <button class="primary" type="button" data-action="approve-scene-audio" data-scene-id="${escapeHtml(scene.scene_id)}" ${revision && validation?.valid ? "" : "disabled"}>${escapeHtml(t("audio.scene.approve"))}</button>
      </div>
    </article>`;
}

export function renderVisuals(visuals, promptPreviews = {}) {
  const scenes = visuals.scenes || [];
  const coverage = visuals.coverage || {};
  const diagnostics = visuals.provider_diagnostics || {};
  const thumbnail = visuals.thumbnail || {};
  return `
    <section class="view wide">
      ${viewHeader(t("visuals.title"), t("visuals.coverage_count", { covered: coverage.covered_scene_count || 0, total: coverage.active_scene_count || scenes.length }), `
        <button type="button" data-action="generate-visual-prompts">${escapeHtml(t("visuals.generate_prompts"))}</button>
        <button type="button" data-action="generate-missing-visuals">${escapeHtml(t("visuals.generate_missing"))}</button>
        <button type="button" data-action="generate-selected-visuals">${escapeHtml(t("visuals.generate_selected"))}</button>
        <button class="primary" type="button" data-action="build-visual-manifest">${escapeHtml(t("visuals.build_manifest"))}</button>
      `)}
      ${visuals.final_script_approved ? "" : `<div class="warning-banner">${escapeHtml(t("visuals.approve_first"))}</div>`}
      <div class="settings-section">
        <div class="panel-heading"><h2>${escapeHtml(t("visuals.coverage.title"))}</h2>${badge(translateStatus(coverage.ready ? "READY" : "INCOMPLETE"), statusClass(coverage.ready ? "READY" : "INCOMPLETE"))}</div>
        <div class="metrics">
          ${metric(t("visuals.active_scenes"), coverage.active_scene_count || 0)}
          ${metric(t("visuals.covered_scenes"), coverage.covered_scene_count || 0)}
          ${metric(t("visuals.provider"), diagnostics.provider || "mock")}
          ${metric(t("visuals.model"), diagnostics.model || "-")}
        </div>
        <label>${escapeHtml(t("visuals.generation_provider"))}
          <select id="visual-provider">
            ${(diagnostics.available_providers || ["mock", "manual"]).map((provider) => `<option value="${escapeHtml(provider)}">${escapeHtml(provider)}</option>`).join("")}
          </select>
        </label>
        <div class="${diagnostics.ready ? "info-banner" : "warning-banner"}">
          ${escapeHtml(t(diagnostics.ready ? "visuals.provider_ready" : "visuals.provider_missing"))}
          ${escapeHtml(t("visuals.manual_available"))}
          ${escapeHtml(t(diagnostics.local_http_configured ? "visuals.local_http_ready" : "visuals.local_http_help"))}
        </div>
        <div class="visual-check-list">
          ${(visuals.consistency || []).map((check) => `
            <div class="check-item">
              ${badge(translateStatus(check.status), statusClass(check.status))}
              <strong>${escapeHtml(localizeVisualCheck(check.key))}</strong>
              <span>${escapeHtml(check.status === "PASS" ? t("visuals.no_issue") : t(`visuals.check.warning.${check.key}`))}</span>
            </div>`).join("")}
        </div>
      </div>
      ${visualEventPlanSection(visuals.visual_event_plan || {})}
      <div class="settings-section">
        <h2>${escapeHtml(t("visuals.scenes.title"))}</h2>
        <div class="visual-scene-list">
          ${scenes.length ? scenes.map((scene) => visualSceneCard(
            visuals.topic,
            scene,
            promptPreviews[scene.scene_id],
          )).join("") : `<div class="empty-state">${escapeHtml(t("visuals.scenes.empty"))}</div>`}
        </div>
      </div>
      ${thumbnailSection(
        visuals.topic,
        thumbnail,
        visuals.thumbnail_hypotheses || {},
      )}
      ${visuals.manifest ? `
        <div class="settings-section">
          <div class="panel-heading"><h2>${escapeHtml(t("visuals.manifest.title"))}</h2>${badge(translateStatus(visuals.manifest.coverage_ready ? "READY" : "INCOMPLETE"), statusClass(visuals.manifest.coverage_ready ? "READY" : "INCOMPLETE"))}</div>
          <div class="metrics">
            ${metric(t("visuals.slots"), visuals.manifest.slots?.length || 0)}
            ${metric(t("visuals.approved_assets"), visuals.manifest.assets?.length || 0)}
            ${metric(t("visuals.thumbnail"), t(visuals.manifest.thumbnail_revision_id ? "status.approved" : "status.missing"))}
          </div>
        </div>` : ""}
    </section>`;
}

function visualEventPlanSection(plan) {
  if (!plan.available) {
    return `
      <div class="settings-section">
        <div class="panel-heading"><h2>${escapeHtml(t("visuals.plan.title"))}</h2>${badge(translateStatus("NOT_STARTED"), "not_started")}</div>
        <div class="warning-banner">${escapeHtml(t("visuals.plan.unavailable"))}</div>
      </div>`;
  }
  const metrics = plan.metrics || {};
  const events = plan.events || [];
  const visibleEvents = events.slice(0, 80);
  const measured = (value) => value == null ? t("visuals.not_measured") : value;
  return `
    <div class="settings-section">
      <div class="panel-heading">
        <h2>${escapeHtml(t("visuals.plan.title"))}</h2>${badge(translateStatus(plan.automated_summary || "REVIEW_REQUIRED"), statusClass(plan.automated_summary || "REVIEW_REQUIRED"))}
      </div>
      <div class="info-banner">
        ${escapeHtml(t("visuals.plan.help"))}
      </div>
      <div class="metrics">
        ${metric(t("visuals.plan.events"), metrics.event_count || 0)}
        ${metric(t("visuals.plan.cadence"), `${measured(metrics.average_visual_event_cadence_sec)} ${t("visuals.seconds_short")}`)}
        ${metric(t("visuals.plan.static_hold"), `${measured(metrics.maximum_static_duration_sec)} ${t("visuals.seconds_short")}`)}
        ${metric(t("visuals.plan.beat_coverage"), metrics.planned_beat_coverage_rate)}
        ${metric(t("visuals.plan.asset_coverage"), metrics.asset_beat_coverage_rate)}
        ${metric(t("visuals.plan.diversity"), metrics.diversity_score)}
        ${metric(t("visuals.plan.duplicates"), measured(metrics.perceptual_duplicate_rate))}
        ${metric(t("visuals.plan.subtitle_conflicts"), measured(metrics.subtitle_safe_area_conflict_rate))}
        ${metric(t("visuals.plan.crop"), measured(metrics.crop_compatibility_rate))}
      </div>
      ${(plan.blockers || []).length ? `<div class="error-banner">${plan.blockers.map(escapeHtml).join("<br>")}</div>` : ""}
      ${(plan.warnings || []).length ? `<div class="warning-banner">${plan.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
      <details>
        <summary>${escapeHtml(t("visuals.plan.formula"))}</summary>
        <code class="mono">${escapeHtml(JSON.stringify(metrics.diversity_components || {}))}</code>
        <p class="muted">${escapeHtml(metrics.diversity_formula || t("visuals.plan.no_formula"))}</p>
      </details>
      <div class="check-list">
        ${visibleEvents.map((event) => `
          <div class="check-item">
            <div class="status-row">
              <strong>${escapeHtml(event.event_id)}</strong>
              ${badge(event.intent)}${badge(event.visual_type)}
            </div>
            <span>${escapeHtml(event.start_sec)}–${escapeHtml(event.end_sec)} ${escapeHtml(t("visuals.seconds_short"))} / ${escapeHtml(event.beat_id)}</span>
            <span>${escapeHtml(event.description)}</span>
            <span class="muted">${escapeHtml(event.event_purpose)} ${escapeHtml(t("visuals.plan.review_note"))}</span>
          </div>`).join("")}
      </div>
      ${events.length > visibleEvents.length ? `<div class="info-banner">${escapeHtml(t("visuals.plan.showing", { shown: visibleEvents.length, total: events.length }))}</div>` : ""}
    </div>`;
}

function visualSceneCard(topic, scene, preview) {
  const prompt = scene.active_prompt || {};
  return `
    <article class="visual-scene-card" data-visual-scene-id="${escapeHtml(scene.scene_id)}">
      <div class="panel-heading">
        <div>
          <label><input class="visual-scene-select" type="checkbox" value="${escapeHtml(scene.scene_id)}"> <strong>${escapeHtml(scene.title)}</strong></label>
          <div class="timestamp mono">${escapeHtml(scene.scene_id)}</div>
        </div>
        <div class="status-row">${badge(t(scene.slots.primary.coverage_ready ? "visuals.covered" : "status.missing"), scene.slots.primary.coverage_ready ? "ready" : "missing")}${scene.prompt_stale ? badge(t("visuals.prompt_stale"), "stale") : ""}</div>
      </div>
      <details class="visual-prompt-editor" ${prompt.prompt_revision_id ? "" : "open"}>
        <summary>${escapeHtml(t("visuals.prompt.title"))} ${prompt.prompt_revision_id ? `&mdash; ${escapeHtml(prompt.prompt_revision_id)}` : `&mdash; ${escapeHtml(t("visuals.prompt.not_generated"))}`}</summary>
        <div class="field-grid three">
          ${visualPromptField("description", t("visuals.prompt.description"), prompt.description, true)}
          ${visualPromptField("subject", t("visuals.prompt.subject"), prompt.subject)}
          ${visualPromptField("environment", t("visuals.prompt.environment"), prompt.environment)}
          ${visualPromptField("composition", t("visuals.prompt.composition"), prompt.composition)}
          ${visualPromptField("camera", t("visuals.prompt.camera"), prompt.camera)}
          ${visualPromptField("lighting", t("visuals.prompt.lighting"), prompt.lighting)}
          ${visualPromptField("style", t("visuals.prompt.style"), prompt.style)}
          ${visualPromptField("aspect_ratio", t("visuals.prompt.aspect"), prompt.aspect_ratio || "16:9")}
          ${visualPromptField("channel_preset", t("visuals.prompt.preset"), prompt.channel_preset)}
          ${visualPromptField("negative_prompt", t("visuals.prompt.negative"), prompt.negative_prompt, true)}
          ${visualPromptField("consistency_notes", t("visuals.prompt.consistency"), prompt.consistency_notes, true)}
          ${visualPromptField("provider", t("visuals.provider"), prompt.provider || "mock")}
          ${visualPromptField("model", t("visuals.model"), prompt.model || "mock-visual-v1")}
          <label>${escapeHtml(t("visuals.prompt.seed"))}<input data-visual-prompt-field="seed" type="number" min="0" value="${escapeHtml(prompt.seed ?? "")}"></label>
        </div>
        <div class="inline-actions">
          <button type="button" data-action="preview-visual-prompt" data-scene-id="${escapeHtml(scene.scene_id)}">${escapeHtml(t("visuals.prompt.preview"))}</button>
          <button type="button" data-action="save-visual-prompt" data-scene-id="${escapeHtml(scene.scene_id)}">${escapeHtml(t("visuals.prompt.save"))}</button>
        </div>
        <div class="info-banner">${escapeHtml(preview?.rendered_prompt || scene.prompt_preview || t("visuals.prompt.preview_help"))}</div>
      </details>
      <div class="visual-slot-grid">
        ${["primary", "secondary", "detail", "transition"].map((kind) => visualSlotCard(topic, scene, kind)).join("")}
      </div>
    </article>`;
}

function visualPromptField(name, label, value, multiline = false) {
  const content = escapeHtml(value || "");
  return `<label class="${multiline ? "full-span" : ""}">${escapeHtml(label)}${multiline
    ? `<textarea data-visual-prompt-field="${name}" rows="3">${content}</textarea>`
    : `<input data-visual-prompt-field="${name}" value="${content}">`}</label>`;
}

function visualSlotCard(topic, scene, slotKind) {
  const slot = scene.slots[slotKind] || {};
  const revision = slot.current_revision;
  const validation = slot.validation;
  const license = revision?.license || {};
  const approved = slot.selection?.approved_revision_id === revision?.asset_revision_id;
  const prefix = `${scene.scene_id}-${slotKind}`;
  return `
    <section class="visual-slot-card">
      <div class="panel-heading">
        <strong>${escapeHtml(t(`visuals.slot.${slotKind}`))}${slot.required ? " *" : ""}</strong>
        <div class="status-row">${badge(translateStatus(approved ? "APPROVED" : (revision ? "DRAFT" : "NOT_STARTED")), statusClass(approved ? "APPROVED" : (revision ? "DRAFT" : "NOT_STARTED")))}${validation ? badge(translateStatus(validation.status), statusClass(validation.status)) : ""}${slot.stale ? badge(translateStatus("STALE"), "stale") : ""}</div>
      </div>
      ${revision ? `
        <img class="visual-preview" src="/api/topics/${encodeURIComponent(topic)}/visuals/revisions/${encodeURIComponent(revision.asset_revision_id)}/preview" alt="${escapeHtml(t("visuals.slot.preview_alt", { scene: scene.title, slot: t(`visuals.slot.${slotKind}`) }))}">
        <div class="metrics compact-metrics">
          ${metric(t("visuals.type"), revision.media_type)}
          ${metric(t("visuals.dimensions"), `${revision.width} × ${revision.height}`)}
          ${metric(t("visuals.ratio"), revision.aspect_ratio)}
          ${metric(t("visuals.source"), revision.source_type)}
        </div>
        <div class="timestamp">${escapeHtml(t("visuals.license"))}: ${escapeHtml(license.license_name || t("visuals.license_missing"))}${license.author ? ` / ${escapeHtml(license.author)}` : ""}</div>
        ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        ${validation?.errors?.length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}` : `<div class="visual-placeholder">${escapeHtml(t("visuals.slot.empty"))}</div>`}
      <div class="visual-import-fields">
        <label>${escapeHtml(t("visuals.file"))}<input id="visual-file-${escapeHtml(prefix)}" type="file" accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm"></label>
        <label>${escapeHtml(t("visuals.license"))}<input id="visual-license-${escapeHtml(prefix)}" placeholder="${escapeHtml(t("visuals.license_placeholder"))}" value="${escapeHtml(license.license_name || "")}"></label>
        <label>${escapeHtml(t("visuals.author"))}<input id="visual-author-${escapeHtml(prefix)}" value="${escapeHtml(license.author || "")}"></label>
        <label>${escapeHtml(t("visuals.source_url"))}<input id="visual-url-${escapeHtml(prefix)}" value="${escapeHtml(license.source_url || "")}"></label>
        <label class="full-span">${escapeHtml(t("visuals.usage_notes"))}<input id="visual-notes-${escapeHtml(prefix)}" value="${escapeHtml(license.usage_notes || "")}"></label>
      </div>
      <div class="inline-actions">
        <button type="button" data-action="import-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}">${escapeHtml(t("visuals.import_replace"))}</button>
        <button class="primary" type="button" data-action="approve-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}" ${revision && validation?.valid && !slot.stale ? "" : "disabled"}>${escapeHtml(t("common.approve"))}</button>
        <button class="danger" type="button" data-action="detach-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}" data-approved="${approved ? "true" : "false"}" ${revision ? "" : "disabled"}>${escapeHtml(t("visuals.remove_slot"))}</button>
      </div>
    </section>`;
}

function thumbnailSection(topic, thumbnail, hypotheses) {
  const revision = thumbnail.current_revision;
  const validation = thumbnail.validation;
  const license = revision?.license || {};
  const safe = revision?.title_safe_area || {
    left: 0.08,
    top: 0.08,
    right: 0.92,
    bottom: 0.92,
  };
  return `
    <div class="settings-section">
      <div class="panel-heading"><h2>${escapeHtml(t("visuals.thumbnail"))}</h2>${badge(translateStatus(thumbnail.approval_state || "DRAFT"), statusClass(thumbnail.approval_state || "DRAFT"))}</div>
      <div class="thumbnail-layout">
        <div>
          ${revision ? `<img class="thumbnail-preview" src="/api/topics/${encodeURIComponent(topic)}/visuals/thumbnail/${encodeURIComponent(revision.thumbnail_revision_id)}/preview" alt="${escapeHtml(t("visuals.thumbnail.preview"))}">` : `<div class="visual-placeholder thumbnail-placeholder">${escapeHtml(t("visuals.thumbnail.empty"))}</div>`}
          ${revision ? `<div class="metrics">${metric(t("visuals.dimensions"), `${revision.width} × ${revision.height}`)}${metric(t("visuals.ratio"), revision.aspect_ratio)}${metric(t("deliver.metric.size"), formatBytes(revision.size_bytes))}</div>` : ""}
          ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        </div>
        <div class="field-grid">
          <label class="full-span">${escapeHtml(t("visuals.thumbnail.prompt"))}<textarea id="thumbnail-prompt" rows="4">${escapeHtml(revision?.prompt || "")}</textarea></label>
          <label>${escapeHtml(t("visuals.safe.left"))}<input id="thumbnail-safe-left" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.left)}"></label>
          <label>${escapeHtml(t("visuals.safe.top"))}<input id="thumbnail-safe-top" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.top)}"></label>
          <label>${escapeHtml(t("visuals.safe.right"))}<input id="thumbnail-safe-right" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.right)}"></label>
          <label>${escapeHtml(t("visuals.safe.bottom"))}<input id="thumbnail-safe-bottom" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.bottom)}"></label>
          <label>${escapeHtml(t("visuals.thumbnail.file"))}<input id="thumbnail-file" type="file" accept="image/png,image/jpeg,image/webp"></label>
          <label>${escapeHtml(t("visuals.license"))}<input id="thumbnail-license" value="${escapeHtml(license.license_name || "")}"></label>
          <label>${escapeHtml(t("visuals.author"))}<input id="thumbnail-author" value="${escapeHtml(license.author || "")}"></label>
          <label>${escapeHtml(t("visuals.source_url"))}<input id="thumbnail-url" value="${escapeHtml(license.source_url || "")}"></label>
          <label class="full-span">${escapeHtml(t("visuals.usage_notes"))}<input id="thumbnail-notes" value="${escapeHtml(license.usage_notes || "")}"></label>
          <div class="inline-actions full-span">
            <button type="button" data-action="generate-thumbnail">${escapeHtml(t("visuals.thumbnail.generate"))}</button>
            <button type="button" data-action="import-thumbnail">${escapeHtml(t("visuals.thumbnail.import"))}</button>
            <button class="primary" type="button" data-action="approve-thumbnail" ${revision && validation?.valid ? "" : "disabled"}>${escapeHtml(t("common.approve"))}</button>
          </div>
        </div>
      </div>
      ${thumbnailHypothesesReview(hypotheses)}
    </div>`;
}

function thumbnailHypothesesReview(value) {
  if (!value.available) {
    return `<div class="warning-banner">${escapeHtml(t("visuals.review.unavailable"))}</div>`;
  }
  const hypotheses = value.hypotheses || [];
  const saved = value.promise_review?.review || null;
  return `
    <div class="panel-heading" style="margin-top: 18px">
      <h3>${escapeHtml(t("visuals.review.title"))}</h3>${badge(translateStatus(value.automated_summary || "REVIEW_REQUIRED"), statusClass(value.automated_summary || "REVIEW_REQUIRED"))}
    </div>
    <div class="info-banner">
      ${escapeHtml(t("visuals.review.help"))}
    </div>
    ${(value.warnings || []).length ? `<div class="warning-banner">${value.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    <div class="check-list">
      ${hypotheses.map((hypothesis, index) => `
        <label class="check-item">
          <div class="status-row">
            <input type="radio" name="thumbnail-hypothesis"
                   value="${escapeHtml(hypothesis.hypothesis_id)}"
                   ${saved?.selected_hypothesis_id === hypothesis.hypothesis_id || (!saved && index === 0) ? "checked" : ""}>
            <strong>${escapeHtml(hypothesis.title)}</strong>${badge(hypothesis.angle)}
          </div>
          <span>${escapeHtml(t("visuals.review.thumbnail_text"))}: ${escapeHtml(hypothesis.thumbnail_text)}</span>
          <span>${escapeHtml(hypothesis.thumbnail_concept)}</span>
          <span class="muted">${escapeHtml(hypothesis.promise_alignment_basis)}</span>
          <span class="muted">${escapeHtml(t("visuals.review.boundary"))}: ${escapeHtml(hypothesis.evidence_boundary)}</span>
          <span class="muted">${escapeHtml(t("visuals.review.risk"))}: ${escapeHtml(hypothesis.misleading_risk)}</span>
        </label>`).join("")}
    </div>
    ${saved ? `<div class="info-banner">${escapeHtml(t("visuals.review.latest"))}: <strong>${escapeHtml(t(`visuals.review.decision.${String(saved.decision).toLowerCase()}`))}</strong> / ${escapeHtml(saved.selected_hypothesis_id)} / ${escapeHtml(saved.operator_id)}.${value.promise_review?.stale ? ` ${escapeHtml(t("visuals.review.stale"))}` : ""}</div>` : ""}
    <div class="check-list">
      ${(value.review_checklist || []).map((checkId) => `
        <label class="check-item">
          <input type="checkbox" class="thumbnail-promise-check"
                 data-check-id="${escapeHtml(checkId)}">
          <span>${escapeHtml(t("visuals.review.checked", { item: localizePromiseCheck(checkId) }))}</span>
        </label>`).join("")}
    </div>
    <div class="field-grid" style="margin-top: 12px">
      <label>${escapeHtml(t("visuals.review.operator"))}
        <input id="thumbnail-review-operator" autocomplete="username">
      </label>
      <label>${escapeHtml(t("visuals.review.decision"))}
        <select id="thumbnail-review-decision">
          <option value="REVISIONS_REQUIRED">${escapeHtml(t("visuals.review.decision.revisions_required"))}</option>
          <option value="APPROVED">${escapeHtml(t("visuals.review.decision.approved"))}</option>
        </select>
      </label>
      <label class="full-span">${escapeHtml(t("visuals.review.notes"))}
        <textarea id="thumbnail-review-notes" rows="3" placeholder="${escapeHtml(t("visuals.review.notes_placeholder"))}"></textarea>
      </label>
      <button type="button" data-action="save-thumbnail-promise-review">${escapeHtml(t("visuals.review.save"))}</button>
    </div>`;
}

function localizeVisualCheck(key) {
  const translated = t(`visuals.check.${key}`);
  return translated.startsWith("⟦") ? String(key || "—").replaceAll("_", " ") : translated;
}

function localizePromiseCheck(key) {
  const translated = t(`visuals.review.check.${key}`);
  return translated.startsWith("⟦") ? String(key || "—").replaceAll("_", " ") : translated;
}

export function renderRender(rendering, selectedLog = null, planPreview = null) {
  const readiness = rendering.readiness || {};
  const defaults = rendering.defaults || {};
  const profile = defaults.profile || rendering.profiles?.[0] || {};
  const jobs = (rendering.jobs || []).slice().reverse();
  const active = jobs.find((job) =>
    ["queued", "running", "cancelling"].includes(job.status)
  );
  const current = rendering.current_video_revision;
  const validation = rendering.validation;
  const musicAssets = rendering.music_assets || [];
  const estimate = readiness.estimated_duration_sec
    ? t("render.estimate", { duration: formatDuration(readiness.estimated_duration_sec), count: readiness.scene_count })
    : t("render.local_assembly");
  return `
    <section class="view wide">
      ${viewHeader(t("render.title"), estimate, `
        <button type="button" data-action="preview-render-plan" ${readiness.plan_ready ? "" : "disabled"}>${escapeHtml(t("render.preview_plan"))}</button>
        <button class="primary" type="button" data-action="start-render" ${readiness.ready && !active ? "" : "disabled"}>${escapeHtml(t("render.start"))}</button>
      `)}
      <div class="status-row" style="margin-bottom: 14px">
        ${badge(translateStatus(readiness.ready ? "READY" : "BLOCKED"), statusClass(readiness.ready ? "READY" : "BLOCKED"))}
        <span class="muted">${escapeHtml(t(readiness.tools_ready ? "render.tools.ready" : "render.tools.missing"))}</span>
      </div>
      ${readiness.ready ? "" : `<div class="warning-banner">${escapeHtml(renderReadinessMessage(readiness))}</div>`}
      <div class="render-layout">
        <div>
          <div class="settings-section">
            <div class="panel-heading"><h2>${escapeHtml(t("render.profile.title"))}</h2>${badge(profile.aspect_ratio || "16:9")}</div>
            <div class="field-grid three">
              <label>${escapeHtml(t("render.profile"))}<select id="render-profile">
                ${(rendering.profiles || []).map((item) => `<option value="${escapeHtml(item.profile_id)}">${escapeHtml(item.profile_id)} / ${item.width}x${item.height}</option>`).join("")}
              </select></label>
              <label>${escapeHtml(t("render.fps"))}<input id="render-fps" type="number" min="1" max="120" step="1" value="${escapeHtml(profile.fps || 30)}"></label>
              <label>${escapeHtml(t("render.motion"))}<select id="render-motion">${["static", "slow_zoom", "slow_pan"].map((item) => `<option value="${item}" ${defaults.motion_preset === item ? "selected" : ""}>${escapeHtml(t(`render.motion.${item}`))}</option>`).join("")}</select></label>
              <label>${escapeHtml(t("render.transition"))}<select id="render-transition">${["none", "crossfade"].map((item) => `<option value="${item}" ${defaults.transition === item ? "selected" : ""}>${escapeHtml(t(`render.transition.${item}`))}</option>`).join("")}</select></label>
              <label>${escapeHtml(t("render.transition_duration"))}<input id="render-transition-duration" type="number" min="0" max="3" step="0.05" value="${escapeHtml(defaults.transition_duration_sec ?? 0.35)}"></label>
              <label>${escapeHtml(t("render.music"))}<select id="render-music"><option value="">${escapeHtml(t("render.no_music"))}</option>${musicAssets.map((asset) => `<option value="${escapeHtml(asset.asset_id)}">${escapeHtml(asset.original_name)}</option>`).join("")}</select></label>
              <label>${escapeHtml(t("render.music_volume"))}<input id="render-music-volume" type="number" min="0" max="1" step="0.01" value="${escapeHtml(defaults.music_volume ?? 0.12)}"></label>
              <label>${escapeHtml(t("render.ducking"))}<input id="render-ducking" type="number" min="-40" max="0" step="1" value="${escapeHtml(defaults.ducking_db ?? -12)}"></label>
              <label>${escapeHtml(t("render.audio_fade"))}<input id="render-audio-fade" type="number" min="0" max="10" step="0.1" value="${escapeHtml(defaults.audio_fade_sec ?? 0.5)}"></label>
              <label><input id="render-embed-subtitles" type="checkbox" ${defaults.embed_subtitle_track !== false ? "checked" : ""}> ${escapeHtml(t("render.embed_subtitles"))}</label>
              <label><input id="render-burn-subtitles" type="checkbox" ${defaults.burn_subtitles ? "checked" : ""}> ${escapeHtml(t("render.burn_subtitles"))}</label>
              <label><input id="render-placeholder" type="checkbox"> ${escapeHtml(t("render.placeholder"))}</label>
            </div>
            <div class="info-banner">${escapeHtml(t("render.placeholder_help"))}</div>
          </div>
          ${active ? renderActiveRender(active) : ""}
          ${current ? `
            <div class="settings-section">
              <div class="panel-heading"><h2>${escapeHtml(t("render.output.title"))}</h2>${badge(translateStatus(current.validation_state), statusClass(current.validation_state))}</div>
              <video class="render-preview" controls preload="metadata" src="/api/topics/${encodeURIComponent(rendering.topic)}/render/video/content" aria-label="${escapeHtml(t("deliver.preview_label"))}"></video>
              <div class="metrics compact-metrics">
                ${metric(t("deliver.metric.duration"), formatDuration(current.duration_sec))}
                ${metric(t("deliver.metric.resolution"), `${current.width} × ${current.height}`)}
                ${metric(t("render.fps"), current.frame_rate)}
                ${metric(t("render.codecs"), `${current.video_codec} / ${current.audio_codec}`)}
                ${metric(t("deliver.metric.size"), formatBytes(current.output_size_bytes))}
                ${metric("SHA-256", shortHash(current.output_sha256))}
              </div>
              <div class="inline-actions">
                <button type="button" data-action="open-final-video">${escapeHtml(t("deliver.open_file"))}</button>
                <button type="button" data-action="open-final-video-folder">${escapeHtml(t("deliver.open_folder"))}</button>
                <a href="/api/topics/${encodeURIComponent(rendering.topic)}/render/subtitles/content" target="_blank" rel="noopener">${escapeHtml(t("render.open_subtitles"))}</a>
                <button type="button" data-action="navigate" data-view="export">${escapeHtml(t("workflow.deliver.action"))}</button>
              </div>
            </div>` : ""}
          ${validation ? renderMediaValidation(validation) : ""}
        </div>
        <aside>
          ${planPreview ? `
            <div class="panel">
              <div class="panel-heading"><h2>${escapeHtml(t("render.plan.title"))}</h2>${badge(t("render.plan.deterministic"))}</div>
              <div class="metrics">${metric(t("render.scenes"), planPreview.scenes?.length || 0)}${metric(t("deliver.metric.duration"), formatDuration(planPreview.total_duration_sec))}</div>
              <details class="technical-details"><summary>${escapeHtml(t("overview.technical_details"))}</summary><div class="timestamp mono">${escapeHtml(planPreview.plan_id)} / ${shortHash(planPreview.plan_sha256)}</div></details>
            </div>` : ""}
          <div class="panel">
            <div class="panel-heading"><h2>${escapeHtml(t("render.history.title"))}</h2>${badge(`${rendering.video_revisions?.length || 0}`)}</div>
            <div class="revision-list" style="margin-top: 12px">
              ${(rendering.video_revisions || []).slice().reverse().map((revision) => `
                <details class="revision-item render-history-item">
                  <summary><span><strong class="mono">${escapeHtml(revision.video_revision_id)}</strong><span class="timestamp">${formatLocalizedDate(revision.created_at)} / ${formatDuration(revision.duration_sec)}</span></span>${badge(translateStatus(revision.validation_state), statusClass(revision.validation_state))}</summary>
                  <video class="render-history-preview" controls preload="metadata" src="/api/topics/${encodeURIComponent(rendering.topic)}/render/video/${encodeURIComponent(revision.video_revision_id)}/content" aria-label="${escapeHtml(t("render.history.preview"))}"></video>
                </details>`).join("") || `<div class="muted">${escapeHtml(t("render.history.empty"))}</div>`}
            </div>
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>${escapeHtml(t("render.jobs.title"))}</h2>${badge(jobs.length)}</div>
            <div class="render-job-list">
              ${jobs.map(renderJobSummary).join("") || `<div class="muted">${escapeHtml(t("render.jobs.empty"))}</div>`}
            </div>
            ${selectedLog ? `<pre class="render-log">${escapeHtml(selectedLog.log || t("render.log.empty"))}</pre>` : ""}
          </div>
        </aside>
      </div>
    </section>`;
}

function renderActiveRender(job) {
  const percent = Math.round(Number(job.progress || 0) * 100);
  return `
    <div class="settings-section">
      <div class="panel-heading"><h2>${escapeHtml(t("render.active.title"))}</h2>${badge(translateStatus(job.status), statusClass(job.status))}</div>
      <progress max="100" value="${percent}">${percent}%</progress>
      <div class="status-row"><strong>${percent}%</strong><span>${escapeHtml(t(`render.stage.${job.current_stage || "finalizing"}`))}</span></div>
      <div class="inline-actions">
        <button type="button" data-action="show-render-log" data-job-id="${escapeHtml(job.job_id)}">${escapeHtml(t("render.logs"))}</button>
        <button type="button" data-action="cancel-render-job" data-job-id="${escapeHtml(job.job_id)}" ${job.status === "cancelling" ? "disabled" : ""}>${escapeHtml(t("common.cancel"))}</button>
      </div>
      <details class="technical-details"><summary>${escapeHtml(t("overview.technical_details"))}</summary><span class="mono">${escapeHtml(job.job_id)}</span></details>
    </div>`;
}

function renderJobSummary(job) {
  const active = ["queued", "running", "cancelling"].includes(job.status);
  return `
    <div class="render-job-item">
      <div class="status-row"><strong class="mono">${escapeHtml(job.job_id)}</strong>${badge(translateStatus(job.status), statusClass(job.status))}</div>
      <div class="timestamp">${Math.round(Number(job.progress || 0) * 100)}% / ${formatLocalizedDate(job.created_at)}</div>
      ${job.error ? `<div class="error-banner">${escapeHtml(job.error)}</div>` : ""}
      <div class="inline-actions">
        <button type="button" data-action="show-render-log" data-job-id="${escapeHtml(job.job_id)}">${escapeHtml(t("render.logs"))}</button>
        ${active ? `<button type="button" data-action="cancel-render-job" data-job-id="${escapeHtml(job.job_id)}" ${job.status === "cancelling" ? "disabled" : ""}>${escapeHtml(t("common.cancel"))}</button>` : ""}
      </div>
    </div>`;
}

function renderMediaValidation(validation) {
  const checks = Object.entries(validation.checks || {});
  return `
    <div class="settings-section">
      <div class="panel-heading"><h2>${escapeHtml(t("render.validation.title"))}</h2>${badge(translateStatus(validation.status), statusClass(validation.status))}</div>
      <div class="check-list">
        ${checks.map(([key, passed]) => `<div class="check-item"><strong>${escapeHtml(localizeMediaCheck(key))}</strong><span>${escapeHtml(t(passed ? "render.validation.verified" : "render.validation.failed"))}</span>${badge(translateStatus(passed ? "PASS" : "FAIL"), statusClass(passed ? "PASS" : "FAIL"))}</div>`).join("")}
      </div>
      ${(validation.errors || []).length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}
      ${(validation.warnings || []).length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    </div>`;
}

function renderReadinessMessage(readiness) {
  if (!readiness.plan_ready) return t("render.blocker.plan");
  if (!readiness.tools_ready) return t("render.blocker.tools");
  return t("render.blocker.inputs");
}

function localizeMediaCheck(key) {
  const translated = t(`render.validation.${key}`);
  return translated.startsWith("⟦") ? String(key).replaceAll("_", " ") : translated;
}

function contentQualityDetails(summary) {
  if (!summary.available) return `<div class="empty-state">${escapeHtml(t("quality.empty.content"))}</div>`;
  const metrics = summary.metrics || {};
  const evidence = summary.evidence || [];
  const rubric = summary.editorial_rubric || {};
  const rubricDimensions = rubric.dimensions || [];
  const sourceAnchors = summary.source_anchors || [];
  const editorialReview = summary.editorial_review || {};
  const savedReview = editorialReview.review || null;
  return `
    <div class="metrics" style="margin-top: 14px">
      ${metric(t("metric.words"), metrics.word_count)}
      ${metric(t("quality.metric.scenes"), metrics.scene_count)}
      ${metric(t("quality.metric.duration"), formatDuration(metrics.estimated_duration_sec))}
      ${metric(t("quality.metric.target"), formatDuration(metrics.target_duration_sec))}
      ${metric(t("quality.metric.repeated_sentences"), metrics.repeated_sentence_count)}
      ${metric(t("quality.metric.repeated_ngrams"), metrics.repeated_ngram_count)}
      ${metric(t("quality.metric.unsupported"), metrics.unsupported_claim_count)}
      ${metric(t("quality.metric.contradictions"), metrics.contradicted_claim_count)}
      ${metric(t("quality.metric.sources"), sourceAnchors.length)}
    </div>
    ${summary.stale ? `<div class="warning-banner">${escapeHtml(t("quality.stale_report"))}</div>` : ""}
    ${(summary.blockers || []).length ? `<div class="error-banner"><strong>${escapeHtml(t("quality.blockers"))}</strong><br>${summary.blockers.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.warnings || []).length ? `<div class="warning-banner"><strong>${escapeHtml(t("quality.warnings"))}</strong><br>${summary.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.recommendations || []).length ? `<div class="info-banner"><strong>${escapeHtml(t("quality.recommendations"))}</strong><br>${summary.recommendations.map(escapeHtml).join("<br>")}</div>` : ""}
    ${rubricDimensions.length ? `
      <div class="panel-heading" style="margin-top: 18px">
        <h3>${escapeHtml(t("quality.rubric.title"))}</h3>${badge(translateStatus(rubric.automated_summary || "REVIEW_REQUIRED"), statusClass(rubric.automated_summary || "REVIEW_REQUIRED"))}
      </div>
      <div class="info-banner">
        ${escapeHtml(t("quality.rubric.help"))}
      </div>
      <div class="check-list">
        ${rubricDimensions.map((dimension) => `
          <div class="check-item">
            <div class="status-row">
              <strong>${escapeHtml(localizeQualityDimension(dimension.dimension_id))}</strong>
              ${badge(translateStatus(dimension.status), statusClass(dimension.status))}
            </div>
            <span>${escapeHtml(dimension.explanation)}</span>
            <span class="muted">${escapeHtml(dimension.remediation)}</span>
            <code class="mono">${escapeHtml(JSON.stringify(dimension.measured_evidence || {}))}</code>
          </div>`).join("")}
      </div>
      ${(rubric.limitations || []).length ? `<div class="warning-banner">${rubric.limitations.map(escapeHtml).join("<br>")}</div>` : ""}
      ${savedReview ? `
        <div class="info-banner">
          ${escapeHtml(t("quality.review.latest"))}: <strong>${escapeHtml(t(`quality.review.decision.${String(savedReview.decision).toLowerCase()}`))}</strong>
          / ${escapeHtml(savedReview.operator_id)} / ${formatLocalizedDate(savedReview.created_at)}.
          ${editorialReview.stale ? escapeHtml(t("quality.review.stale")) : ""}
        </div>` : ""}
      ${!summary.stale ? `
        <div class="settings-section">
          <h3>${escapeHtml(t("quality.review.title"))}</h3>
          <p class="muted">${escapeHtml(t("quality.review.help"))}</p>
          <div class="check-list">
            ${rubricDimensions.map((dimension) => `
              <label class="check-item">
                <input type="checkbox" class="editorial-check"
                       data-dimension-id="${escapeHtml(dimension.dimension_id)}">
                <span>${escapeHtml(t("quality.review.checked", { item: localizeQualityDimension(dimension.dimension_id) }))}</span>
              </label>`).join("")}
          </div>
          <div class="field-grid" style="margin-top: 12px">
            <label>${escapeHtml(t("quality.review.operator"))}
              <input id="editorial-review-operator" autocomplete="username">
            </label>
            <label>${escapeHtml(t("quality.review.decision"))}
              <select id="editorial-review-decision">
                <option value="REVISIONS_REQUIRED">${escapeHtml(t("quality.review.decision.revisions_required"))}</option>
                <option value="APPROVED">${escapeHtml(t("quality.review.decision.approved"))}</option>
              </select>
            </label>
            <label class="full-span">${escapeHtml(t("quality.review.notes"))}
              <textarea id="editorial-review-notes" rows="3"
                        placeholder="${escapeHtml(t("quality.review.notes_placeholder"))}"></textarea>
            </label>
          </div>
          <button type="button" data-action="save-editorial-review">${escapeHtml(t("quality.review.save"))}</button>
        </div>` : ""}` : ""}
    ${(summary.unresolved_claims || []).length ? `
      <div class="panel-heading" style="margin-top: 18px"><h3>${escapeHtml(t("quality.claims.unresolved"))}</h3></div>
      <div class="check-list">
        ${summary.unresolved_claims.map((claim) => `
          <div class="check-item">
            <strong>${escapeHtml(claim.support_type)}</strong>
            <span>${escapeHtml(claim.claim)}</span>
            <span>${escapeHtml(Math.round((claim.confidence || 0) * 100))}%</span>
          </div>`).join("")}
      </div>` : ""}
    ${evidence.length ? `
      <div class="panel-heading" style="margin-top: 18px"><h3>${escapeHtml(t("quality.claims.evidence"))}</h3></div>
      <div class="evidence-list">
        ${evidence.map((result) => `
          <article class="evidence-item">
            <div class="status-row"><strong>${escapeHtml(result.claim)}</strong>${badge(result.support_type)}</div>
            <div class="timestamp">${escapeHtml(t("quality.claims.confidence"))} ${escapeHtml(Math.round((result.confidence || 0) * 100))}% / ${escapeHtml(t("quality.claims.contradiction"))} ${escapeHtml(result.contradiction_state)}</div>
            ${(result.evidence || []).map((item) => `
              <p><span class="mono">${escapeHtml(item.source_id)}</span> ${escapeHtml(item.source_excerpt || item.snippet)} (${escapeHtml(item.trust)})</p>
            `).join("") || `<p class="muted">${escapeHtml(t("quality.claims.no_excerpt"))}</p>`}
          </article>`).join("")}
      </div>` : ""}
    <div class="timestamp">${escapeHtml(t("metric.revision"))} ${escapeHtml(summary.revision_id || "-")} / ${formatLocalizedDate(summary.created_at)}</div>`;
}

function localizeQualityDimension(key) {
  const translated = t(`quality.dimension.${key}`);
  return translated.startsWith("⟦") ? String(key || "—").replaceAll("_", " ") : translated;
}

export function renderDoctor(diagnostics, recovery, logs = null) {
  const issues = recovery?.issues || [];
  const migrationRequired = diagnostics.release?.status === "MIGRATION_REQUIRED";
  const groups = doctorGroups(diagnostics.checks || []);
  const ready = diagnostics.status === "READY";
  return `
    <section class="view wide doctor-view">
      ${viewHeader(t("doctor.title"), t("doctor.subtitle"), `
        <button type="button" data-action="run-diagnostics">${escapeHtml(t("doctor.run_again"))}</button>
        <button type="button" data-action="open-support-bundle">${escapeHtml(t("doctor.support.open"))}</button>
        <button type="button" data-action="open-global" data-view="app_settings">${escapeHtml(t("doctor.open_settings"))}</button>
      `)}
      ${diagnostics.first_run || migrationRequired
        ? firstRunGuide(diagnostics, migrationRequired)
        : ""}
      <section class="doctor-summary ${ready ? "is-ready" : "needs-action"}">
        <div><span class="eyebrow">${escapeHtml(t("doctor.summary.label"))}</span><h2>${escapeHtml(t(ready ? "doctor.summary.ready" : "doctor.summary.action"))}</h2><p>${escapeHtml(t(ready ? "doctor.summary.ready_help" : "doctor.summary.action_help"))}</p></div>
        ${badge(translateStatus(diagnostics.status), ready ? "ready" : "warning")}
      </section>
      <div class="doctor-group-grid">
        ${groups.map((group) => renderDoctorGroup(group)).join("")}
      </div>
      <details class="panel doctor-technical">
        <summary>${escapeHtml(t("doctor.technical.show"))}</summary>
        <p class="muted">${escapeHtml(t("doctor.technical.help"))}</p>
        <div class="diagnostic-list">
          ${(diagnostics.checks || []).map((check) => `
            <article class="diagnostic-item">
              <div class="status-row"><strong>${escapeHtml(t(`doctor.check.${check.key}`))}</strong>${badge(translateStatus(check.status), statusClass(check.status))}</div>
              <p>${escapeHtml(check.message)}</p>
              ${check.status === "PASS" ? "" : `<p class="muted">${escapeHtml(t("doctor.recommended"))}: ${escapeHtml(check.action)}</p>`}
            </article>`).join("")}
        </div>
        <div class="panel-heading"><h3>${escapeHtml(t("doctor.logs.title"))}</h3><span class="muted">${escapeHtml(logs?.log_root || t("doctor.logs.no_root"))}</span></div>
        <div class="diagnostic-list">
          ${(logs?.entries || []).length ? logs.entries.map((entry) => `
            <details class="diagnostic-item">
              <summary>${escapeHtml(entry.source)} / ${escapeHtml(formatBytes(entry.size_bytes))}</summary>
              <pre>${escapeHtml((entry.lines || []).slice(-40).join("\n") || t("doctor.logs.empty_lines"))}</pre>
            </details>`).join("") : `<div class="empty-state">${escapeHtml(t("doctor.logs.empty"))}</div>`}
        </div>
      </details>
      <div class="panel-heading" style="margin-top: 22px">
        <h2>${escapeHtml(t("doctor.recovery.title"))}</h2>
        <div class="inline-actions">
          <span>${escapeHtml(translateStatus(recovery.status))} / ${escapeHtml(t("doctor.recovery.issue_count", { count: issues.length }))}</span>
          <button type="button" data-action="rebuild-registry">${escapeHtml(t("doctor.recovery.rebuild"))}</button>
        </div>
      </div>
      <div class="recovery-list">
        ${issues.length ? issues.map((issue) => `
          <article class="recovery-item">
            <div class="status-row"><strong>${escapeHtml(issue.type.replaceAll("_", " "))}</strong>${badge(issue.severity)}</div>
            <p>${escapeHtml(issue.topic_id || "System")} — ${escapeHtml(issue.message)}</p>
            <div class="inline-actions">
              ${issue.actions.includes("repair") ? `<button type="button" data-action="repair-issue" data-issue-id="${escapeHtml(issue.issue_id)}">${escapeHtml(t("doctor.recovery.repair"))}</button>` : ""}
              ${issue.actions.includes("detach") ? `<button type="button" data-action="detach-project" data-topic-id="${escapeHtml(issue.topic_id)}">${escapeHtml(t("doctor.recovery.detach"))}</button>` : ""}
              ${issue.actions.includes("archive") ? `<button type="button" data-action="archive-issue" data-issue-id="${escapeHtml(issue.issue_id)}">${escapeHtml(t("doctor.recovery.archive"))}</button>` : ""}
              ${issue.actions.includes("restore_backup") ? `<button type="button" data-action="open-global" data-view="backups">${escapeHtml(t("doctor.recovery.restore_backup"))}</button>` : ""}
              ${issue.actions.includes("delete_safely") ? `<button class="danger" type="button" data-action="safe-delete-project" data-topic-id="${escapeHtml(issue.topic_id)}">${escapeHtml(t("doctor.recovery.move_trash"))}</button>` : ""}
            </div>
          </article>`).join("") : `<div class="panel empty-state">${escapeHtml(t("doctor.recovery.empty"))}</div>`}
      </div>
      ${(recovery.recovery_moves || []).length ? `
        <div class="panel-heading" style="margin-top: 22px"><h2>${escapeHtml(t("doctor.recovery.moves"))}</h2></div>
        <div class="recovery-list">
          ${recovery.recovery_moves.filter((move) => !move.restored_at).map((move) => `
            <article class="recovery-item">
              <strong>${escapeHtml(move.move_id)}</strong>
              <p>${escapeHtml(move.mode)} / ${escapeHtml(move.topic_id)}</p>
              <button type="button" data-action="restore-recovery-move" data-move-id="${escapeHtml(move.move_id)}">${escapeHtml(t("prompt.history.restore"))}</button>
            </article>`).join("")}
        </div>` : ""}
      ${renderSupportBundleDialog()}
    </section>`;
}

function doctorGroups(checks) {
  const definitions = [
    ["environment", ["release_compatibility", "python", "dependencies", "path_budget", "application_port"]],
    ["storage", ["data_dir", "output_dir", "export_dir", "backup_dir"]],
    ["text", ["text_provider"]],
    ["narration", ["tts_provider"]],
    ["video", ["ffmpeg"]],
    ["projects", ["registry"]],
  ];
  return definitions.map(([key, keys]) => {
    const items = checks.filter((check) => keys.includes(check.key));
    const status = items.some((item) => item.status === "FAIL")
      ? "FAIL"
      : items.some((item) => item.status === "WARN")
      ? "WARN"
      : "PASS";
    return { key, status, items };
  });
}

function renderDoctorGroup(group) {
  const ready = group.status === "PASS";
  const ffmpeg = group.items.find((item) => item.key === "ffmpeg");
  return `
    <article class="doctor-group-card">
      <div class="status-row"><span class="doctor-group-icon" aria-hidden="true">${doctorGroupIcon(group.key)}</span>${badge(translateStatus(group.status), ready ? "ready" : "warning")}</div>
      <h2>${escapeHtml(t(`doctor.group.${group.key}.title`))}</h2>
      <p>${escapeHtml(t(`doctor.group.${group.key}.${ready ? "ready" : "setup"}`))}</p>
      ${group.key === "video" && !ready ? `<strong>${escapeHtml(ffmpeg?.status === "WARN" ? t("doctor.ffmpeg.not_found") : t("doctor.ffmpeg.problem"))}</strong><div class="inline-actions"><button type="button" data-action="detect-media-tools">${escapeHtml(t("doctor.ffmpeg.detect"))}</button><button type="button" data-action="browse-media-tools">${escapeHtml(t("doctor.ffmpeg.browse"))}</button><button type="button" data-action="open-ffmpeg-help">${escapeHtml(t("doctor.ffmpeg.help"))}</button></div>` : ""}
      ${["storage", "text", "narration"].includes(group.key) && !ready ? `<button type="button" data-action="open-global" data-view="app_settings">${escapeHtml(t("doctor.configure"))}</button>` : ""}
    </article>`;
}

function doctorGroupIcon(key) {
  return { environment: "E", storage: "S", text: "AI", narration: "N", video: "V", projects: "P" }[key] || "i";
}

function renderSupportBundleDialog() {
  const exclusions = ["api_keys", "project_sources", "scripts", "provider_responses", "media"];
  return `
    <dialog id="support-bundle-dialog" class="support-bundle-dialog">
      <form class="dialog-form" method="dialog">
        <div><span class="eyebrow">${escapeHtml(t("doctor.support.privacy"))}</span><h2>${escapeHtml(t("doctor.support.title"))}</h2><p>${escapeHtml(t("doctor.support.help"))}</p></div>
        <fieldset><legend>${escapeHtml(t("doctor.support.include"))}</legend>
          <label><input id="support-include-diagnostics" type="checkbox" checked> ${escapeHtml(t("doctor.support.diagnostics"))}</label>
          <label><input id="support-include-logs" type="checkbox" checked> ${escapeHtml(t("doctor.support.logs"))}</label>
        </fieldset>
        <fieldset><legend>${escapeHtml(t("doctor.support.exclude"))}</legend>
          ${exclusions.map((key) => `<label><input type="checkbox" checked disabled> ${escapeHtml(t(`doctor.support.exclude.${key}`))}</label>`).join("")}
        </fieldset>
        <label><input id="support-anonymize-paths" type="checkbox" checked> ${escapeHtml(t("doctor.support.anonymize"))}</label>
        <div class="dialog-actions"><button type="button" data-action="close-support-bundle">${escapeHtml(t("common.cancel"))}</button><button class="primary" type="button" data-action="create-support-bundle">${escapeHtml(t("doctor.support.create"))}</button></div>
      </form>
    </dialog>`;
}

function firstRunGuide(diagnostics, migrationRequired) {
  const schemaBlocked = !diagnostics.release;
  return `
    <section class="setup-guide" aria-labelledby="setup-guide-title">
      <div>
        <div class="eyebrow">${escapeHtml(t("doctor.first_run.eyebrow"))}</div>
        <h2 id="setup-guide-title">${escapeHtml(t("doctor.first_run.title"))}</h2>
        <p>${escapeHtml(t("doctor.first_run.help"))}</p>
      </div>
      <ol class="setup-steps">
        <li class="setup-step">
          <div>${badge(schemaBlocked ? "BLOCKED" : (migrationRequired ? "ACTION REQUIRED" : "READY"))}</div>
          <div>
            <strong>${escapeHtml(t("doctor.first_run.schema.title"))}</strong>
            <p>${schemaBlocked
              ? escapeHtml(t("doctor.first_run.schema.blocked"))
              : migrationRequired
              ? `Runtime schema ${escapeHtml(diagnostics.release?.runtime_schema_version || "not initialized")} must be migrated to ${escapeHtml(diagnostics.release?.data_schema_version || "current")}. Existing projects are backed up first.`
              : escapeHtml(t("doctor.first_run.schema.ready"))}</p>
          </div>
          ${migrationRequired
            ? `<button class="primary" type="button" data-action="run-migration">${escapeHtml(t("doctor.first_run.migrate"))}</button>`
            : ""}
        </li>
        <li class="setup-step">
          <div>${badge(diagnostics.first_run ? "ACTION REQUIRED" : "READY")}</div>
          <div>
            <strong>${escapeHtml(t("doctor.first_run.settings.title"))}</strong>
            <p>${escapeHtml(t("doctor.first_run.settings.help"))}</p>
          </div>
          <button type="button" data-action="open-global" data-view="app_settings">${escapeHtml(t("doctor.open_settings"))}</button>
        </li>
        <li class="setup-step">
          <div>${badge("NEXT")}</div>
          <div>
            <strong>${escapeHtml(t("doctor.first_run.project.title"))}</strong>
            <p>${escapeHtml(t("doctor.first_run.project.help"))}</p>
          </div>
          <button type="button" data-action="show-projects">${escapeHtml(t("doctor.first_run.projects"))}</button>
        </li>
      </ol>
    </section>`;
}

export function renderAppSettings(
  snapshot,
  qualification = null,
  activeTab = "basic",
  diagnostics = null,
) {
  const settings = snapshot.settings;
  const secrets = snapshot.secret_status;
  const secretStore = snapshot.secret_store || {};
  const privacy = snapshot.provider_privacy || {};
  const pricing = snapshot.pricing || {};
  const paths = snapshot.resolved_paths || {};
  const textQualification = (qualification?.providers || []).find((item) => item.kind === "text");
  const ffmpegCheck = (diagnostics?.checks || []).find((item) => item.key === "ffmpeg");
  const remote = privacy.remote_consent_required === true;
  return `
    <section class="view wide settings-view">
      ${viewHeader(t("settings.title"), t("settings.subtitle"), `
        <button class="primary" type="button" data-action="save-app-settings">${escapeHtml(t("settings.save"))}</button>
      `)}
      <nav class="settings-tabs segmented" aria-label="${escapeHtml(t("settings.tabs.label"))}">
        ${settingsTabButton("basic", activeTab)}
        ${settingsTabButton("advanced", activeTab)}
        ${settingsTabButton("privacy", activeTab)}
      </nav>
      ${privacy.migration_required ? `<div class="error-banner"><strong>${escapeHtml(t("settings.remote.legacy.title"))}</strong> ${escapeHtml(t("settings.remote.legacy.body"))}</div>` : ""}

      <section class="settings-tab-panel" data-settings-panel="basic" ${activeTab === "basic" ? "" : "hidden"}>
        <div class="settings-readiness-grid">
          ${settingsReadinessCard("text", textQualification?.state || (settings.text_provider === "mock" ? "NOT_TESTED" : "NOT_CONFIGURED"))}
          ${settingsReadinessCard("narration", settings.tts_provider === "not_configured" ? "NOT_CONFIGURED" : "NOT_TESTED")}
          ${settingsReadinessCard("video", ffmpegCheck?.status === "PASS" ? "READY" : "NOT_CONFIGURED")}
        </div>
        <div class="settings-section">
          <div class="settings-section-heading"><div><span class="eyebrow">${escapeHtml(t("settings.basic"))}</span><h2>${escapeHtml(t("settings.defaults.title"))}</h2></div></div>
          <div class="field-grid three">
            <label>${escapeHtml(t("settings.interface_language"))}
              <select id="setting-interface-language"><option value="en" ${document.documentElement.lang === "en" ? "selected" : ""}>${escapeHtml(t("language.english"))}</option><option value="ru" ${document.documentElement.lang === "ru" ? "selected" : ""}>${escapeHtml(t("language.russian"))}</option></select>
            </label>
            <label>${escapeHtml(t("field_help.default_language.label"))}${renderFieldHelp("default_language")}
              <select id="setting-default-language"><option value="English" ${settings.default_language === "English" ? "selected" : ""}>${escapeHtml(t("language.english"))}</option><option value="Russian" ${settings.default_language === "Russian" ? "selected" : ""}>${escapeHtml(t("language.russian"))}</option></select>
            </label>
            <label>${escapeHtml(t("field_help.channel_style.label"))}${renderFieldHelp("channel_style")}
              <select id="setting-default-channel-style">${["documentary", "cinematic_documentary", "educational", "historical", "science", "mystery", "true_crime"].map((value) => `<option value="${value}" ${settings.default_channel_style === value ? "selected" : ""}>${escapeHtml(t(`style.${value}`))}</option>`).join("")}</select>
            </label>
            <label>${escapeHtml(t("field_help.default_duration.label"))}${renderFieldHelp("default_duration")}<input id="setting-default-duration" type="number" min="1" max="360" value="${Math.round(settings.default_target_duration_sec / 60)}"></label>
          </div>
        </div>
        <div class="settings-section">
          <h2>${escapeHtml(t("settings.text.title"))}</h2>
          <div class="field-grid three">
            <label>${escapeHtml(t("field_help.text_provider.label"))}${renderFieldHelp("text_provider")}
              <select id="setting-text-provider">${["mock", "local_http", "remote_http", "openai"].map((value) => `<option value="${value}" ${settings.text_provider === value ? "selected" : ""}>${escapeHtml(providerLabel(value))}</option>`).join("")}</select>
            </label>
            <label>${escapeHtml(t("field_help.model.label"))}${renderFieldHelp("model")}<input id="setting-text-model" value="${escapeHtml(settings.text_model)}"></label>
          </div>
        </div>
        <div class="settings-section">
          <h2>${escapeHtml(t("settings.narration.title"))}</h2>
          <div class="field-grid three">
            <label>${escapeHtml(t("field_help.tts_provider.label"))}${renderFieldHelp("tts_provider")}<select id="setting-tts-provider">${["not_configured", "mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${settings.tts_provider === value ? "selected" : ""}>${escapeHtml(providerLabel(value))}</option>`).join("")}</select></label>
            <label>${escapeHtml(t("field_help.tts_voice.label"))}${renderFieldHelp("tts_voice")}<input id="setting-tts-voice" value="${escapeHtml(settings.tts_voice)}"></label>
          </div>
        </div>
        <div class="settings-section">
          <div class="settings-section-heading"><div><h2>${escapeHtml(t("field_help.provider_qualification.label"))}</h2><p>${escapeHtml(t("field_help.provider_qualification.short"))}</p></div></div>
          <div class="check-list">${(qualification?.providers || []).map((provider) => `<div class="check-item"><strong>${escapeHtml(t(`settings.provider.kind.${provider.kind}`))}</strong><span>${escapeHtml(providerLabel(provider.provider))}</span>${badge(translateStatus(provider.state))}</div>`).join("") || `<div class="empty-state">${escapeHtml(t("settings.qualification.empty"))}</div>`}</div>
        </div>
      </section>

      <section class="settings-tab-panel" data-settings-panel="advanced" ${activeTab === "advanced" ? "" : "hidden"}>
        <div class="info-banner">${escapeHtml(t("settings.advanced.intro"))}</div>
        <div class="settings-section">
          <h2>${escapeHtml(t("settings.text.advanced"))}</h2>
          <div class="field-grid three">
            <label class="full-span">${escapeHtml(t("field_help.endpoint.label"))}${renderFieldHelp("endpoint", { detailed: true })}<input id="setting-text-endpoint" value="${escapeHtml(settings.text_endpoint)}"><span class="field-note">${escapeHtml(t("settings.remote.host_preview"))}: <strong id="setting-remote-host-preview">${escapeHtml(privacy.hostname || t("settings.remote.host_unknown"))}</strong></span></label>
            <label>${escapeHtml(t("field_help.timeout.label"))}${renderFieldHelp("timeout", { detailed: true })}<input id="setting-text-timeout-sec" type="number" min="1" max="3600" value="${settings.text_timeout_sec}"></label>
            <label>${escapeHtml(t("field_help.retry_count.label"))}${renderFieldHelp("retry_count", { detailed: true })}<input id="setting-retry-count" type="number" min="0" max="10" value="${settings.retry_count}"></label>
            <label>${escapeHtml(t("field_help.text_api_key.label"))}${renderFieldHelp("text_api_key", { detailed: true })}<input id="setting-text-api-key" type="password" autocomplete="new-password" placeholder="${escapeHtml(t("settings.secret.placeholder"))}"></label>
            ${secrets.text_api_key ? `<label><input id="setting-clear-text-api-key" type="checkbox"> ${escapeHtml(t("settings.secret.delete_text"))}</label>` : ""}
          </div>
        </div>
        <div class="settings-section">
          <h2>${escapeHtml(t("settings.engine.title"))}</h2>
          <div class="field-grid three">
            <label>${escapeHtml(t("field_help.application_port.label"))}${renderFieldHelp("application_port", { detailed: true })}<input id="setting-application-port" type="number" min="1024" max="65535" value="${settings.application_port}"></label>
            <label>${escapeHtml(t("field_help.ffmpeg_path.label"))}${renderFieldHelp("ffmpeg_path", { detailed: true })}<input id="setting-ffmpeg-path" value="${escapeHtml(settings.ffmpeg_path)}"></label>
            <label>${escapeHtml(t("field_help.ffprobe_path.label"))}${renderFieldHelp("ffprobe_path", { detailed: true })}<input id="setting-ffprobe-path" value="${escapeHtml(settings.ffprobe_path)}"></label>
            <label>${escapeHtml(t("field_help.asset_size_limit.label"))}${renderFieldHelp("asset_size_limit", { detailed: true })}<input id="setting-max-asset-size" type="number" min="1" max="2048" value="${settings.max_asset_size_mb}"></label>
            <label>${escapeHtml(t("settings.scheduler"))}<input value="${escapeHtml(t("settings.scheduler.auto"))}" disabled></label>
          </div>
          <div class="inline-actions settings-tool-actions"><button type="button" data-action="detect-media-tools">${escapeHtml(t("doctor.ffmpeg.detect"))}</button><button type="button" data-action="browse-media-tools">${escapeHtml(t("doctor.ffmpeg.browse"))}</button><button type="button" data-action="open-ffmpeg-help">${escapeHtml(t("doctor.ffmpeg.help"))}</button></div>
        </div>
        <div class="settings-section">
          <h2>${escapeHtml(t("settings.narration.advanced"))}</h2>
          <div class="field-grid three">
            <label>${escapeHtml(t("field_help.tts_model.label"))}${renderFieldHelp("tts_model", { detailed: true })}<input id="setting-tts-model" value="${escapeHtml(settings.tts_model)}"></label>
            <label>${escapeHtml(t("field_help.tts_endpoint.label"))}${renderFieldHelp("tts_endpoint", { detailed: true })}<input id="setting-tts-endpoint" value="${escapeHtml(settings.tts_endpoint)}"></label>
            <label>${escapeHtml(t("field_help.tts_timeout.label"))}${renderFieldHelp("tts_timeout", { detailed: true })}<input id="setting-tts-timeout-sec" type="number" min="1" max="3600" value="${settings.tts_timeout_sec}"></label>
            <label>${escapeHtml(t("field_help.tts_api_key.label"))}${renderFieldHelp("tts_api_key", { detailed: true })}<input id="setting-tts-api-key" type="password" autocomplete="new-password" placeholder="${escapeHtml(t("settings.secret.placeholder"))}"></label>
            ${secrets.tts_api_key ? `<label><input id="setting-clear-tts-api-key" type="checkbox"> ${escapeHtml(t("settings.secret.delete_tts"))}</label>` : ""}
          </div>
        </div>
        <div class="settings-section">
          <h2>${escapeHtml(t("field_help.pricing_information.label"))}</h2>
          <p>${escapeHtml(t("field_help.pricing_information.short"))}</p>
          <div class="check-list">${[pricing.text, pricing.tts].filter(Boolean).map((estimate) => `<div class="check-item"><strong>${escapeHtml(providerLabel(estimate.provider))} / ${escapeHtml(estimate.model)}</strong><span>${escapeHtml(estimate.status === "CURRENT" ? t("settings.pricing.current") : t("settings.pricing.unknown"))}</span>${badge(translateStatus(estimate.status))}</div>`).join("") || `<div class="empty-state">${escapeHtml(t("settings.pricing.empty"))}</div>`}</div>
          <details class="technical-details"><summary>${escapeHtml(t("overview.technical_details"))}</summary><span class="mono">${escapeHtml(pricing.catalog_version || t("settings.unavailable"))}</span></details>
        </div>
      </section>

      <section class="settings-tab-panel" data-settings-panel="privacy" ${activeTab === "privacy" ? "" : "hidden"}>
        <div class="privacy-hero panel"><div class="privacy-mark" aria-hidden="true">⌂</div><div><h2>${escapeHtml(t("settings.privacy.local.title"))}</h2><p>${escapeHtml(t("settings.privacy.local.body"))}</p></div></div>
        <div class="storage-card-grid">
          ${settingsFolderCard("projects", paths.data_dir)}
          ${settingsFolderCard("outputs", paths.output_dir)}
          ${settingsFolderCard("exports", paths.export_dir)}
          ${settingsFolderCard("backups", paths.backup_dir)}
          ${settingsFolderCard("logs", paths.logs_dir)}
        </div>
        <div class="settings-section">
          <details><summary>${escapeHtml(t("settings.storage.change"))}</summary><div class="field-grid" style="margin-top:12px">
            <label>${escapeHtml(t("field_help.data_dir.label"))}${renderFieldHelp("data_dir", { detailed: true })}<input id="setting-data-dir" value="${escapeHtml(settings.data_dir)}"></label>
            <label>${escapeHtml(t("field_help.output_dir.label"))}${renderFieldHelp("output_dir", { detailed: true })}<input id="setting-output-dir" value="${escapeHtml(settings.output_dir)}"></label>
            <label>${escapeHtml(t("field_help.export_dir.label"))}${renderFieldHelp("export_dir", { detailed: true })}<input id="setting-export-dir" value="${escapeHtml(settings.export_dir)}"></label>
            <label>${escapeHtml(t("field_help.backup_dir.label"))}${renderFieldHelp("backup_dir", { detailed: true })}<input id="setting-backup-dir" value="${escapeHtml(settings.backup_dir)}"></label>
          </div></details>
        </div>
        <div class="provider-privacy-card ${remote ? "remote" : "local"}">
          <div><span class="eyebrow">${escapeHtml(t(remote ? "settings.remote" : "settings.local"))}</span><h2>${escapeHtml(t(remote ? "settings.remote.title" : "settings.local.title"))}</h2><p>${escapeHtml(t(remote ? "settings.remote.body" : "settings.local.body", { host: privacy.hostname || "" }))}</p></div>
          ${remote ? `<label><input id="setting-text-remote-consent" type="checkbox" ${privacy.remote_consent_recorded ? "checked" : ""}> ${escapeHtml(t("settings.remote.consent", { host: privacy.hostname || "" }))}</label>` : `<input id="setting-text-remote-consent" type="checkbox" hidden disabled>`}
        </div>
        <div class="settings-section"><h2>${escapeHtml(t("settings.secrets.title"))}</h2><p>${escapeHtml(t("settings.secrets.body"))}</p>${secretStore.portable_fallback_warning ? `<div class="warning-banner"><strong>${escapeHtml(t("settings.secrets.portable.title"))}</strong><label><input id="setting-portable-secret-consent" type="checkbox"> ${escapeHtml(t("settings.secrets.portable.consent"))}</label></div>` : `<div class="info-banner">${escapeHtml(t("settings.secrets.protected", { backend: secretStore.backend || t("settings.secrets.platform") }))}</div>`}</div>
      </section>
    </section>`;
}

function settingsTabButton(tab, activeTab) {
  return `<button type="button" data-action="settings-tab" data-tab="${tab}" class="${activeTab === tab ? "active" : ""}" aria-selected="${activeTab === tab}">${escapeHtml(t(`settings.tab.${tab}`))}</button>`;
}

function settingsReadinessCard(kind, state) {
  const ready = ["READY", "QUALIFIED"].includes(state);
  return `<article class="settings-readiness-card ${ready ? "ready" : "needs-setup"}"><span class="settings-readiness-icon" aria-hidden="true">${ready ? "✓" : "!"}</span><div><strong>${escapeHtml(t(`settings.readiness.${kind}`))}</strong><p>${escapeHtml(t(ready ? "settings.readiness.ready" : "settings.readiness.setup"))}</p></div>${badge(translateStatus(state))}</article>`;
}

function settingsFolderCard(folder, path) {
  return `<article class="storage-card"><span class="storage-icon" aria-hidden="true">⌂</span><div><strong>${escapeHtml(t(`settings.folder.${folder}`))}</strong><code>${escapeHtml(path || "—")}</code></div><button type="button" data-action="open-known-folder" data-folder="${folder}">${escapeHtml(t("settings.open_folder"))}</button></article>`;
}

function providerLabel(provider) {
  const translated = t(`settings.provider.${provider}`);
  return translated.startsWith("⟦") ? String(provider || "—") : translated;
}

export function renderBackups(backups, projects, selected = null) {
  return `
    <section class="view wide">
      ${viewHeader(t("backups.title"), t("backups.subtitle"), `
        <button type="button" data-action="create-all-backup">${escapeHtml(t("backups.all"))}</button>
      `)}
      <div class="settings-section field-grid three">
        <label>${escapeHtml(t("backups.project"))}
          <select id="backup-topic-id">
            ${projects.filter((project) => !project.error).map((project) => `<option value="${escapeHtml(project.topic_id)}">${escapeHtml(project.title)} / ${escapeHtml(project.topic_id)}</option>`).join("")}
          </select>
        </label>
        <label><input id="backup-include-exports" type="checkbox"> ${escapeHtml(t("backups.include_exports"))}</label>
        <div><button class="primary" type="button" data-action="create-project-backup" ${projects.length ? "" : "disabled"}>${escapeHtml(t("backups.project_action"))}</button></div>
      </div>
      <div class="backup-list">
        ${backups.length ? backups.map((backup) => `
          <article class="backup-item">
            <div class="status-row"><strong>${escapeHtml(backup.backup_id)}</strong>${badge(t(backup.valid === false ? "backups.corrupt" : "backups.verified"), backup.valid === false ? "failed" : "ready")}</div>
            <p>${backup.valid === false
              ? escapeHtml(backup.error)
              : `${escapeHtml(t("backups.summary", { type: backup.backup_type, projects: backup.project_count || backup.projects?.length || 0, files: backup.file_count }))}`}</p>
            ${backup.valid === false ? "" : `<button type="button" data-action="inspect-backup" data-backup-id="${escapeHtml(backup.backup_id)}">${escapeHtml(t("backups.inspect"))}</button>`}
          </article>`).join("") : `<div class="panel empty-state">${escapeHtml(t("backups.empty"))}</div>`}
      </div>
      ${selected ? `
        <div class="settings-section">
          <h2>${escapeHtml(t("backups.selected.title"))}</h2>
          <p><strong>${escapeHtml(selected.backup_id)}</strong> / ${escapeHtml(t("backups.selected.summary", { count: selected.file_count }))}</p>
          <label>${escapeHtml(t("backups.source_project"))}
            <select id="restore-source-topic">
              ${selected.projects.map((project) => `<option value="${escapeHtml(project.topic_id)}">${escapeHtml(project.topic_id)}</option>`).join("")}
            </select>
          </label>
          <label>${escapeHtml(t("backups.restore_as"))}
            <input id="restore-target-topic" placeholder="${escapeHtml(t("backups.restore_placeholder"))}">
          </label>
          <button class="primary" type="button" data-action="restore-backup" data-backup-id="${escapeHtml(selected.backup_id)}">${escapeHtml(t("backups.restore"))}</button>
        </div>` : ""}
    </section>`;
}

export function renderFailure(message, retryAction = "refresh") {
  return `
    <section class="view">
      <div class="error-banner">${escapeHtml(message)}</div>
      <button type="button" data-action="${escapeHtml(retryAction)}">${escapeHtml(t("common.retry"))}</button>
    </section>`;
}

export function renderLoading() {
  return `<div class="loading-state">${escapeHtml(t("common.loading"))}</div>`;
}

function renderArtifactVersions(revisions, summary, kind, artifactId) {
  return `
    <div class="panel">
      <div class="panel-heading">
        <h2>${escapeHtml(t("history.versions"))}</h2>
        <button type="button" data-action="load-inline-history" data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}">${escapeHtml(t("prompt.history.refresh"))}</button>
      </div>
      <div class="revision-list" style="margin-top: 12px">
        ${revisions.length ? revisions.slice().reverse().map((revision) => {
          const revisionNumber = revisions.findIndex((item) => item.revision_id === revision.revision_id) + 1;
          return `
          <article class="revision-item friendly-revision">
            <div class="status-row">
              <strong>${escapeHtml(t("prompt.history.revision", { number: revisionNumber }))}</strong>
              ${badge(translateStatus(revision.status))}
            </div>
            <span class="timestamp">${escapeHtml(formatLocalizedDate(revision.created_at))}</span>
            <span>${escapeHtml(t("prompt.history.created_by"))}: ${escapeHtml(localizeRevisionSource(revision.source))}</span>
            <div class="inline-actions">
              <button type="button" data-action="view-inline-revision"
                      data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}"
                      data-revision-id="${escapeHtml(revision.revision_id)}">${escapeHtml(t("history.view"))}</button>
              <button type="button" data-action="restore-inline-revision"
                      data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}"
                      data-revision-id="${escapeHtml(revision.revision_id)}"
                      data-current-sha="${escapeHtml(summary.content_sha256 || "")}">${escapeHtml(t("prompt.history.restore"))}</button>
            </div>
            <details class="technical-details"><summary>${escapeHtml(t("common.details"))}</summary><span class="mono">${escapeHtml(revision.revision_id)}</span></details>
          </article>`;
        }).join("") : `<div class="muted">${escapeHtml(t("history.load"))}</div>`}
      </div>
    </div>`;
}

function staleBanner(summary) {
  if (!summary?.draft_stale && !summary?.approval_stale) return "";
  return `<div class="warning-banner"><strong>${escapeHtml(t("status.stale"))}.</strong> ${escapeHtml(t("status.stale.help"))}</div>`;
}

function localizeRevisionSource(source) {
  const translated = t(`history.source.${String(source || "user").toLowerCase()}`);
  return translated.startsWith("⟦") ? t("history.source.user") : translated;
}

function revisionOptions(revisions, selected) {
  return revisions
    .map((revision, index) => `
      <option value="${escapeHtml(revision.revision_id)}" ${revision.revision_id === selected ? "selected" : ""}>
        ${escapeHtml(t("prompt.history.revision", { number: index + 1 }))} / ${escapeHtml(formatLocalizedDate(revision.created_at))}
      </option>`)
    .join("");
}

function artifactFriendlyName(summary, targets, index) {
  const kind = String(summary?.artifact_kind || "artifact");
  const sameKind = targets.filter((item) => item.artifact_kind === kind);
  const kindIndex = sameKind.findIndex((item) => artifactKey(item) === artifactKey(summary));
  const label = t(`history.artifact.${kind}`);
  if (["scene", "scene_script"].includes(kind)) {
    return `${label} ${kindIndex + 1}`;
  }
  return label || `${t("history.artifact")} ${index + 1}`;
}

function historySafetyClass(state) {
  return {
    SAFE_TO_DELETE: "ready",
    IN_USE: "warning",
    PROTECTED: "blocked",
    UNKNOWN: "warning",
  }[state] || "warning";
}

function artifactKey(summary) {
  return summary ? `${summary.artifact_kind}|${summary.artifact_id}` : "";
}

function promptVariableDefault(definition) {
  if (!Object.prototype.hasOwnProperty.call(definition, "default")) return "";
  return typeof definition.default === "string"
    ? definition.default
    : JSON.stringify(definition.default);
}

function sceneTitle(sceneList, sceneId) {
  return sceneList.scenes.find((scene) => scene.scene_id === sceneId)?.scene?.title || sceneId;
}

function viewHeader(title, subtitle = "", actions = "") {
  return `
    <header class="view-header">
      <div>
        <h1>${escapeHtml(title)}</h1>
        ${subtitle ? `<p>${escapeHtml(subtitle)}</p>` : ""}
      </div>
      ${actions ? `<div class="toolbar">${actions}</div>` : ""}
    </header>`;
}

function badge(value, forcedClass = "") {
  const text = String(value || "NOT_GENERATED");
  return `<span class="badge ${forcedClass || statusClass(text)}">${escapeHtml(text.toUpperCase())}</span>`;
}

function metric(label, value, liveAttribute = "") {
  return `<div class="metric"><span>${escapeHtml(label)}</span><strong ${liveAttribute}>${escapeHtml(value ?? "-")}</strong></div>`;
}

function shortHash(value) {
  const text = String(value || "");
  return /^[0-9a-f]{10,}$/i.test(text) ? text.slice(0, 10) : "-";
}

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "-"
    : new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}

function viewLabel(key) {
  const normalized = String(key || "overview");
  const aliases = {
    app_settings: "settings",
    final_script: "final",
    scene_scripts: "scripts",
    context: "context",
  };
  const translated = t(`view.${aliases[normalized] || normalized}`);
  return translated.startsWith("⟦") ? (VIEW_LABELS[normalized] || normalized) : translated;
}

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "-";
  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function jobDuration(job) {
  if (!job.started_at) return 0;
  const end = job.completed_at ? new Date(job.completed_at) : new Date();
  return Math.max(0, Math.round((end - new Date(job.started_at)) / 1000));
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
