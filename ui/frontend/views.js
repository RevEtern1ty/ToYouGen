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
      const active = currentStage.key === stage.key;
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
    </div>`;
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
      ${viewHeader("Context", "Project source material", `
        <button class="primary" type="button" data-action="save-context">Save</button>
      `)}
      <div class="metrics">
        ${metric("Words", counts.words)}
        ${metric("Characters", counts.characters)}
        ${metric("Lines", context.line_count)}
        ${metric("Modified", formatDate(context.modified_at))}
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
      ${viewHeader("Sources", "Local evidence library; URL fields are metadata only")}
      <div class="split-layout">
        <div>
          <div class="panel">
            <div class="panel-heading"><h2>Paste source text</h2></div>
            <div class="field-grid three" style="margin-top: 12px">
              <label>Title<input id="source-new-title" placeholder="Source title"></label>
              <label>Date<input id="source-new-date" type="date"></label>
              <label>Author<input id="source-new-author"></label>
              <label class="full-span">URL (metadata only)<input id="source-new-url" type="url" placeholder="https://..."></label>
              <label>Trust
                <select id="source-new-trust">${trustOptions("unknown")}</select>
              </label>
              <label class="full-span">Notes<input id="source-new-notes"></label>
              <label class="full-span">Text<textarea id="source-new-content" rows="10" placeholder="Paste factual source material here"></textarea></label>
            </div>
            <button class="primary" type="button" data-action="add-paste-source">Add local source</button>
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>Import file</h2></div>
            <div class="field-grid three" style="margin-top: 12px">
              <label>Title (optional)<input id="source-import-title"></label>
              <label>Trust<select id="source-import-trust">${trustOptions("unknown")}</select></label>
              <label>Text, Markdown, or PDF<input id="source-import-file" type="file" accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf"></label>
            </div>
            <button type="button" data-action="import-source">Import locally</button>
          </div>
        </div>
        <aside class="source-list">
          ${sources.length ? sources.map(renderSourceCard).join("") : '<div class="panel empty-state">No managed sources yet.</div>'}
        </aside>
      </div>
      <div class="info-banner">Checksums prevent duplicate content. Disabled sources stay stored but are excluded from factual evidence. No crawling or URL downloads are performed.</div>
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
          <div><dt>${escapeHtml(t("projects.card.language"))}</dt><dd>${escapeHtml(config.language || "—")}</dd></div>
          <div><dt>${escapeHtml(t("project.field.style"))}</dt><dd>${escapeHtml(config.style || "—")}</dd></div>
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
        ${overviewLatestCard("render", latest.render, "render")}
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
      ${blockers.length ? `<div class="stage-blocker"><strong>${escapeHtml(t("workflow.blockers"))}</strong><span>${escapeHtml(blockers[0])}</span></div>` : ""}
      <button type="button" data-action="navigate" data-view="${escapeHtml(stage.primary_view)}">${escapeHtml(stageAction(stage))}</button>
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

function overviewLatestCard(kind, available, view) {
  return `
    <article class="latest-card ${available ? "available" : ""}">
      <span class="latest-icon" aria-hidden="true">${{ script: "Aa", audio: "◖", render: "▶", export: "↗" }[kind]}</span>
      <div><h3>${escapeHtml(t(`overview.latest_${kind}`))}</h3><p>${escapeHtml(available ? t("common.ready") : t("overview.none_yet"))}</p></div>
      <button type="button" data-action="navigate" data-view="${escapeHtml(view)}">${escapeHtml(t("common.open"))}</button>
    </article>`;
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
        <label>Title<input id="source-${id}-title" value="${escapeHtml(source.title)}"></label>
        <label>Date<input id="source-${id}-date" type="date" value="${escapeHtml(source.source_date || "")}"></label>
        <label>Author<input id="source-${id}-author" value="${escapeHtml(source.author || "")}"></label>
        <label>URL<input id="source-${id}-url" type="url" value="${escapeHtml(source.url || "")}"></label>
        <label>Trust<select id="source-${id}-trust">${trustOptions(source.trust)}</select></label>
        <label><input id="source-${id}-enabled" type="checkbox" ${source.enabled ? "checked" : ""}> Enabled for evidence</label>
        <label class="full-span">Notes<input id="source-${id}-notes" value="${escapeHtml(source.notes || "")}"></label>
      </div>
      <button type="button" data-action="save-source" data-source-id="${id}">Save source metadata</button>
    </article>`;
}

function trustOptions(selected) {
  return ["unknown", "low", "medium", "high"]
    .map((value) => `<option value="${value}" ${selected === value ? "selected" : ""}>${value}</option>`)
    .join("");
}

export function renderPrompts(prompt, preview = null) {
  const active = prompt.active;
  const schema = active.variable_schema || {};
  const variables = Object.entries(schema);
  return `
    <section class="view wide">
      ${viewHeader("Prompts", "Versioned topic templates", `
        <button class="secondary" type="button" data-action="reset-prompt">Reset to default</button>
        <button class="secondary" type="button" data-action="preview-prompt">Preview</button>
        <button class="primary" type="button" data-action="save-prompt">Save revision</button>
      `)}
      <div class="segmented">
        ${["outline", "scene_plan", "scene_script"].map((stage) => `
          <button type="button" data-action="select-prompt-stage" data-stage="${stage}"
                  class="${prompt.stage === stage ? "active" : ""}">
            ${stage.replaceAll("_", " ")}
          </button>`).join("")}
      </div>
      <div class="split-layout" style="margin-top: 14px">
        <div>
          <div class="editor-panel">
            <div class="editor-heading">
              <h2>${escapeHtml(active.name)}</h2>
              <div class="badge-row">
                ${badge(active.scope)}
                ${badge(prompt.validation.valid ? "VALID" : "INVALID")}
              </div>
            </div>
            <div class="editor-body field-grid">
              <label>Name
                <input id="prompt-name" data-dirty="true" value="${escapeHtml(active.name)}">
              </label>
              <label>Description
                <input id="prompt-description" data-dirty="true" value="${escapeHtml(active.description)}">
              </label>
              <label class="full-span">System template
                <textarea id="prompt-system" class="code-editor" data-dirty="true">${escapeHtml(active.system_template)}</textarea>
              </label>
              <label class="full-span">User template
                <textarea id="prompt-user" class="code-editor" data-dirty="true">${escapeHtml(active.user_template)}</textarea>
              </label>
              <label class="full-span">Variable schema (JSON)
                <textarea id="prompt-schema" class="code-editor" data-dirty="true">${escapeHtml(JSON.stringify(schema, null, 2))}</textarea>
              </label>
            </div>
          </div>
        </div>
        <aside>
          <div class="panel">
            <div class="panel-heading">
              <h2>Variables</h2>
              <span class="badge">${variables.length}</span>
            </div>
            <div class="field-grid" style="margin-top: 12px">
              ${variables.length ? variables.map(([name, definition]) => `
                <label class="full-span">${escapeHtml(name)}
                  <input class="prompt-variable" data-variable="${escapeHtml(name)}"
                         placeholder="${escapeHtml(definition.type || "string")}"
                         value="${escapeHtml(promptVariableDefault(definition))}">
                </label>`).join("") : '<div class="muted full-span">No variables</div>'}
            </div>
          </div>
          <div class="panel">
            <div class="panel-heading">
              <h2>Rendered preview</h2>
              ${preview ? badge("PREVIEW") : ""}
            </div>
            ${preview ? `
              <h3>System</h3>
              <pre>${escapeHtml(preview.system_text)}</pre>
              <h3>User</h3>
              <pre>${escapeHtml(preview.user_text)}</pre>` :
              '<div class="empty-state">No preview</div>'}
          </div>
          ${renderPromptHistory(prompt)}
        </aside>
      </div>
    </section>`;
}

function renderPromptHistory(prompt) {
  const revisions = prompt.revisions || [];
  return `
    <div class="panel">
      <div class="panel-heading">
        <h2>History</h2>
        <button type="button" data-action="load-prompt-history">Refresh</button>
      </div>
      <div class="revision-list" style="margin-top: 12px">
        ${revisions.length ? revisions.slice().reverse().map((revision) => `
          <div class="revision-item">
            <strong>${escapeHtml(revision.name)}</strong>
            <span class="mono">${escapeHtml(revision.prompt_revision_id)}</span>
            <span class="timestamp">${formatDate(revision.created_at)}</span>
            <div class="inline-actions">
              <button type="button" data-action="compare-prompt" data-revision-id="${escapeHtml(revision.prompt_revision_id)}">Compare</button>
              <button type="button" data-action="restore-prompt" data-revision-id="${escapeHtml(revision.prompt_revision_id)}">Restore</button>
            </div>
          </div>`).join("") : '<div class="muted">No topic revisions</div>'}
      </div>
      ${prompt.diff ? `<pre class="diff-view" style="margin-top: 12px">${escapeHtml(prompt.diff)}</pre>` : ""}
    </div>`;
}

export function renderOutline(outline, mode, revisions = []) {
  const content = outline.outline;
  const summary = outline.summary;
  return `
    <section class="view wide">
      ${viewHeader("Outline", "Structured story plan", `
        <button class="secondary" type="button" data-action="generate-outline">Generate</button>
        <button class="secondary" type="button" data-action="save-outline">Save draft</button>
        <button class="primary" type="button" data-action="approve-outline" ${content ? "" : "disabled"}>Approve</button>
      `)}
      ${staleBanner(summary)}
      <div class="editor-panel">
        <div class="editor-heading">
          <div class="status-row">
            <h2>Outline editor</h2>
            ${badge(artifactStatus(summary))}
            <span class="mono">${shortHash(summary.content_sha256)}</span>
          </div>
          <div class="segmented">
            <button type="button" data-action="outline-mode" data-mode="structured" class="${mode === "structured" ? "active" : ""}">Structured</button>
            <button type="button" data-action="outline-mode" data-mode="raw" class="${mode === "raw" ? "active" : ""}">Raw JSON</button>
          </div>
        </div>
        <div class="editor-body">
          ${content ? (mode === "raw" ? renderOutlineRaw(content) : renderOutlineStructured(content)) : `
            <div class="empty-state">
              <button class="primary" type="button" data-action="generate-outline">Generate outline</button>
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
      <label>Title
        <input id="outline-title" data-dirty="true" value="${escapeHtml(content.title)}">
      </label>
      <label>Language
        <input id="outline-language" data-dirty="true" value="${escapeHtml(content.language)}">
      </label>
      <label>Style
        <input id="outline-style" data-dirty="true" value="${escapeHtml(content.style)}">
      </label>
      <label>Target duration (seconds)
        <input id="outline-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(content.target_duration_sec)}">
      </label>
    </div>
    <div class="panel-heading" style="margin-top: 20px">
      <h2>Sections</h2>
      <button type="button" data-action="add-outline-section">Add section</button>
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
        <button class="icon-button compact" type="button" data-action="remove-outline-section" data-index="${index}" title="Remove section" aria-label="Remove outline section">&times;</button>
      </div>
      <div class="field-grid">
        <label>Stable ID
          <input data-field="id" data-dirty="true" value="${escapeHtml(section.id)}">
        </label>
        <label>Title
          <input data-field="title" data-dirty="true" value="${escapeHtml(section.title)}">
        </label>
        <label class="full-span">Purpose
          <textarea data-field="purpose" data-dirty="true">${escapeHtml(section.purpose)}</textarea>
        </label>
        <label class="full-span">Key points (one per line)
          <textarea data-field="key_points" data-dirty="true">${escapeHtml((section.key_points || []).join("\n"))}</textarea>
        </label>
        <label>Estimated duration (seconds)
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
      ${viewHeader("Scenes", `${scenes.length} active scene${scenes.length === 1 ? "" : "s"}`, `
        <button class="secondary" type="button" data-action="generate-scenes">Generate scenes</button>
        <button class="secondary" type="button" data-action="add-scene" ${sceneList.scene_plan_content_sha256 ? "" : "disabled"}>Add scene</button>
        <button class="primary" type="button" data-action="approve-all-scenes" ${scenes.length ? "" : "disabled"}>Approve all</button>
      `)}
      ${staleBanner(sceneList.scene_plan_summary)}
      <div class="scene-layout">
        <aside class="panel">
          <div class="scene-list">
            ${scenes.length ? scenes.map((item, index) => `
              <button class="scene-list-item ${selected?.scene_id === item.scene_id ? "active" : ""}"
                      type="button" data-action="select-scene" data-scene-id="${escapeHtml(item.scene_id)}">
                <span class="scene-number">${String(index + 1).padStart(2, "0")} / ${escapeHtml(item.scene_id)}</span>
                <strong>${escapeHtml(item.scene?.title || "Untitled scene")}</strong>
                <span>${badge(artifactStatus(item.summary))}</span>
              </button>`).join("") : '<div class="muted">No scenes</div>'}
          </div>
        </aside>
        <div>
          ${selected ? renderSceneEditor(selected, scenes, outline) : `
            <div class="panel empty-state">
              <button class="primary" type="button" data-action="generate-scenes">Generate scenes</button>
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
          <h2>${escapeHtml(item.scene_id)}</h2>
          ${badge(artifactStatus(item.summary))}
        </div>
        <div class="inline-actions">
          <button class="icon-button compact" type="button" data-action="move-scene-up" title="Move up" aria-label="Move scene up" ${index <= 0 ? "disabled" : ""}>&uarr;</button>
          <button class="icon-button compact" type="button" data-action="move-scene-down" title="Move down" aria-label="Move scene down" ${index >= scenes.length - 1 ? "disabled" : ""}>&darr;</button>
          <button type="button" data-action="regenerate-scene">Regenerate</button>
          <button type="button" data-action="save-scene">Save</button>
          <button class="primary" type="button" data-action="approve-scene">Approve</button>
          <button class="danger" type="button" data-action="delete-scene" ${scenes.length <= 1 ? "disabled" : ""}>Remove</button>
        </div>
      </div>
      <div class="editor-body field-grid">
        <label>Title
          <input id="scene-title" data-dirty="true" value="${escapeHtml(scene.title)}">
        </label>
        <label>Outline section
          <select id="scene-section" data-dirty="true">
            ${sections.map((section) => `
              <option value="${escapeHtml(section.id)}" ${scene.section_id === section.id ? "selected" : ""}>${escapeHtml(section.title)}</option>`).join("")}
          </select>
        </label>
        <label class="full-span">Narration goal
          <textarea id="scene-goal" data-dirty="true">${escapeHtml(scene.narration_goal)}</textarea>
        </label>
        <label class="full-span">Visual summary
          <textarea id="scene-visual" data-dirty="true">${escapeHtml(scene.visual_summary)}</textarea>
        </label>
        <label>Mood
          <input id="scene-mood" data-dirty="true" value="${escapeHtml(scene.mood)}">
        </label>
        <label>Target duration
          <input id="scene-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(scene.duration_sec_estimate)}">
        </label>
        <label>Image count
          <input id="scene-images" type="number" min="1" data-dirty="true" value="${escapeHtml(scene.image_count)}">
        </label>
        <label>Status
          <input id="scene-status" data-dirty="true" value="${escapeHtml(scene.status || "planned")}">
        </label>
        <label class="full-span">Fact claim IDs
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
      ${viewHeader("Scene Scripts", `${scripts.filter((item) => item.summary.available).length} of ${sceneList.scenes.length} generated`, `
        <button class="secondary" type="button" data-action="generate-missing-scripts">Generate missing</button>
        <button class="secondary" type="button" data-action="regenerate-script" ${selectedId ? "" : "disabled"}>Generate selected</button>
        <button type="button" data-action="save-script" ${selectedId ? "" : "disabled"}>Save</button>
        <button class="primary" type="button" data-action="approve-script" ${content ? "" : "disabled"}>Approve</button>
      `)}
      <div class="script-layout">
        <aside class="panel">
          <div class="scene-list">
            ${sceneList.scenes.map((scene, index) => {
              const script = scripts.find((item) => item.scene_id === scene.scene_id);
              return `
                <button class="scene-list-item ${selectedId === scene.scene_id ? "active" : ""}"
                        type="button" data-action="select-script-scene" data-scene-id="${escapeHtml(scene.scene_id)}">
                  <span class="scene-number">${String(index + 1).padStart(2, "0")} / ${escapeHtml(scene.scene_id)}</span>
                  <strong>${escapeHtml(scene.scene?.title || scene.scene_id)}</strong>
                  ${badge(artifactStatus(script?.summary))}
                </button>`;
            }).join("")}
          </div>
        </aside>
        <div>
          ${selected ? `
            ${staleBanner(selected.summary)}
            <div class="metrics">
              ${metric("Words", counts.words, "data-live-words")}
              ${metric("Characters", counts.characters, "data-live-characters")}
              ${metric("Est. narration", formatDuration(counts.durationSec), "data-live-duration")}
              ${metric("Revision", shortHash(selected.summary.content_sha256))}
            </div>
            <div class="editor-panel">
              <div class="editor-heading">
                <div class="status-row">
                  <h2>${escapeHtml(selectedId)}</h2>
                  ${badge(artifactStatus(selected.summary))}
                </div>
                <button type="button" data-action="load-script-history">History</button>
              </div>
              <div class="editor-body field-grid">
                <label>Title
                  <input id="script-title" data-dirty="true" value="${escapeHtml(content?.title || sceneTitle(sceneList, selectedId))}">
                </label>
                <label>Status
                  <input id="script-status" data-dirty="true" value="${escapeHtml(content?.status || "written")}">
                </label>
                <label>Estimated duration
                  <input id="script-duration" type="number" min="1" data-dirty="true" value="${escapeHtml(content?.estimated_duration_sec || counts.durationSec || 1)}">
                </label>
                <label class="full-span">Narration
                  <textarea id="script-narration" class="script-editor" data-dirty="true">${escapeHtml(narration)}</textarea>
                </label>
              </div>
            </div>
            ${renderArtifactVersions(revisions, selected.summary, "scene_script", selectedId)}
          ` : '<div class="panel empty-state">Select a scene</div>'}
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
      ${viewHeader("Final Script", "Approved scene-script assembly", `
        <button class="secondary" type="button" data-action="assemble-final">Assemble</button>
        <button type="button" data-action="save-final" ${text ? "" : "disabled"}>Save</button>
        <button class="primary" type="button" data-action="approve-final" ${text ? "" : "disabled"}>Approve</button>
        <button type="button" data-action="navigate" data-view="export">Export</button>
      `)}
      ${staleBanner(summary)}
      <div class="metrics">
        ${metric("Words", counts.words, "data-live-words")}
        ${metric("Characters", counts.characters, "data-live-characters")}
        ${metric("Est. narration", formatDuration(counts.durationSec), "data-live-duration")}
        ${metric("State", artifactStatus(summary))}
      </div>
      <div class="editor-panel">
        <div class="editor-heading">
          <div class="status-row">
            <h2>final_script.txt</h2>
            ${badge(artifactStatus(summary))}
          </div>
          <div class="inline-actions">
            <input id="final-search" value="${escapeHtml(search)}" placeholder="Search script">
            <button class="icon-button compact" type="button" data-action="search-final" title="Find next" aria-label="Find next script match">&#8595;</button>
          </div>
        </div>
        <div class="editor-body">
          ${text ? `<textarea id="final-editor" class="script-editor" data-dirty="true">${escapeHtml(text)}</textarea>` :
            '<div class="empty-state"><button class="primary" type="button" data-action="assemble-final">Assemble final script</button></div>'}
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
      ${viewHeader("Quality", "Revision-bound checks", `
        <button type="button" data-action="validate-final" ${final.approved_revision_id ? "" : "disabled"}>Validate</button>
        <button type="button" data-action="analyze-content-quality" ${final.approved_revision_id ? "" : "disabled"}>Analyze content</button>
        <button class="primary" type="button" data-action="fact-check-final" ${final.approved_revision_id ? "" : "disabled"}>Fact-check</button>
      `)}
      <div class="panel">
        <div class="panel-heading">
          <h2>Validation</h2>
          ${badge(qualityStatus(validation))}
        </div>
        ${qualityDetails(validation)}
      </div>
      <div class="panel">
        <div class="panel-heading">
          <h2>Content quality</h2>
          ${badge(qualityStatus(content))}
        </div>
        ${contentQualityDetails(content)}
      </div>
      <div class="panel">
        <div class="panel-heading">
          <h2>Fact-check</h2>
          ${badge(qualityStatus(facts))}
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
  if (!summary.available) return '<div class="empty-state">No report</div>';
  return `
    <div class="metrics" style="margin-top: 14px">
      ${Object.entries(summary.metrics || {}).slice(0, 4).map(([key, value]) => metric(key.replaceAll("_", " "), value)).join("")}
    </div>
    ${summary.stale ? `<div class="warning-banner">Report is bound to an older revision: ${escapeHtml(summary.stale_reason)}</div>` : ""}
    ${(summary.errors || []).length ? `<div class="error-banner">${summary.errors.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.warnings || []).length ? `<div class="warning-banner">${summary.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    <div class="timestamp">Revision ${escapeHtml(summary.revision_id || "-")} / ${formatDate(summary.created_at || summary.timestamp)}</div>`;
}

export function renderHistory(workspace, history) {
  const targets = workspace.artifact_summaries;
  const activeKey = history?.targetKey || artifactKey(targets[0]);
  const revisions = history?.revisions || [];
  return `
    <section class="view wide">
      ${viewHeader("History", "Immutable artifact revisions", `
        <button type="button" data-action="load-history">Refresh</button>
      `)}
      <div class="field-grid three">
        <label>Artifact
          <select id="history-target">
            ${targets.map((summary) => `
              <option value="${escapeHtml(artifactKey(summary))}" ${artifactKey(summary) === activeKey ? "selected" : ""}>
                ${escapeHtml(summary.artifact_kind)} / ${escapeHtml(summary.artifact_id)}
              </option>`).join("")}
          </select>
        </label>
        <label>Left revision
          <select id="history-left">
            ${revisionOptions(revisions, history?.left)}
          </select>
        </label>
        <label>Right revision
          <select id="history-right">
            ${revisionOptions(revisions, history?.right || revisions.at(-1)?.revision_id)}
          </select>
        </label>
      </div>
      <div class="toolbar" style="margin: 14px 0">
        <button type="button" data-action="compare-history">Compare</button>
        <button type="button" data-action="restore-history">Restore selected</button>
        <button type="button" data-action="show-history-revision">View content</button>
      </div>
      <div class="split-layout">
        <div class="panel">
          <div class="revision-list">
            ${revisions.length ? revisions.slice().reverse().map((revision) => `
              <button class="revision-item" type="button" data-action="select-history-revision"
                      data-revision-id="${escapeHtml(revision.revision_id)}">
                <strong>${escapeHtml(revision.source)} / ${escapeHtml(revision.status)}</strong>
                <span class="mono">${escapeHtml(revision.revision_id)}</span>
                <span class="timestamp">${formatDate(revision.created_at)}</span>
              </button>`).join("") : '<div class="empty-state">No revisions</div>'}
          </div>
        </div>
        <div>
          ${history?.diff ? `<pre class="diff-view">${escapeHtml(history.diff)}</pre>` : ""}
          ${history?.content !== undefined ? `<pre>${escapeHtml(typeof history.content === "string" ? history.content : JSON.stringify(history.content, null, 2))}</pre>` : ""}
        </div>
      </div>
    </section>`;
}

export function renderJobs(jobs, log = null) {
  return `
    <section class="view wide">
      ${viewHeader("Jobs", `${jobs.length} persisted job${jobs.length === 1 ? "" : "s"}`, `
        <button type="button" data-action="refresh-jobs">Refresh</button>
      `)}
      <div class="job-list">
        ${jobs.length ? jobs.map((job) => renderJob(job)).join("") : '<div class="panel empty-state">No jobs</div>'}
      </div>
      ${log ? `
        <div class="editor-panel" style="margin-top: 16px">
          <div class="editor-heading">
            <h2>${escapeHtml(log.job_id)}</h2>
          </div>
          <pre>${escapeHtml(log.log || "No log entries")}</pre>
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
        <strong>${escapeHtml(job.operation)}</strong>
        <div class="mono">${escapeHtml(job.job_id)}</div>
        <div class="timestamp">Target ${escapeHtml(targetLabel)}</div>
        ${error ? `<div class="error-banner">${escapeHtml(error)}</div>` : ""}
      </div>
      <div>
        <div>${escapeHtml(job.current_stage)}</div>
        <div class="progress-track"><span style="width: ${Number(job.progress) || 0}%"></span></div>
        <div class="timestamp">${Number(job.progress) || 0}% / started ${formatDate(job.started_at || job.requested_at)}</div>
      </div>
      <div>
        ${badge(job.status)}
        <div class="timestamp">${formatDuration(jobDuration(job))}</div>
        <div class="timestamp">Retries ${Number(job.retry_count) || 0}</div>
      </div>
      <div class="job-result">
        <div class="timestamp">${resultRevisions.length ? `${resultRevisions.length} result revision${resultRevisions.length === 1 ? "" : "s"}` : "No result revision"}</div>
        ${resultRevisions.length ? `<div class="mono">${escapeHtml(resultRevisions.join(", "))}</div>` : ""}
        <div class="inline-actions">
          <button type="button" data-action="show-job-log" data-job-id="${escapeHtml(job.job_id)}">Log</button>
          <button type="button" data-action="cancel-job" data-job-id="${escapeHtml(job.job_id)}" ${cancellable ? "" : "disabled"}>Cancel</button>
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
  const youtube = assets.youtube_metadata || {};
  return `
    <section class="view wide">
      ${viewHeader("Export", "First-video production package", `
        <button class="primary" type="button" data-action="create-export"
                ${readiness.status === "NOT_READY" ? "disabled" : ""}>Create package</button>
      `)}
      <div class="status-row" style="margin-bottom: 14px">
        ${badge(readiness.status)}
        ${badge(readiness.quality_gate_state || "blocked")}
        <span class="muted">${readiness.checks.filter((check) => check.status === "READY").length} of ${readiness.checks.length} checks ready</span>
      </div>
      <div class="split-layout">
        <div>
          <div class="panel">
            <div class="panel-heading"><h2>Publish readiness</h2></div>
            <div class="check-list" style="margin-top: 12px">
              ${readiness.checks.map((check) => `
                <div class="check-item">
                  <strong>${escapeHtml(check.category)}</strong>
                  <span>${escapeHtml(check.label)}</span>
                  ${badge(check.status)}
                </div>`).join("")}
            </div>
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>Manual assets</h2></div>
            <div class="field-grid three" style="margin-top: 14px">
              <label>Asset type
                <select id="asset-kind">
                  <option value="scene_image">Scene image</option>
                  <option value="scene_audio">Scene audio</option>
                  <option value="final_voiceover">Final voiceover</option>
                  <option value="background_music">Background music</option>
                  <option value="thumbnail">Thumbnail</option>
                  <option value="subtitle">Subtitle</option>
                </select>
              </label>
              <label>Scene
                <select id="asset-scene">
                  <option value="">Not scene-specific</option>
                  ${sceneList.scenes.map((scene) => `
                    <option value="${escapeHtml(scene.scene_id)}">${escapeHtml(scene.scene_id)} / ${escapeHtml(scene.scene?.title || "")}</option>`).join("")}
                </select>
              </label>
              <label>File
                <input id="asset-file" type="file">
              </label>
            </div>
            <div class="toolbar" style="margin-top: 12px">
              <button type="button" data-action="upload-asset">Import asset</button>
            </div>
            <div class="asset-list" style="margin-top: 14px">
              ${assets.assets.length ? assets.assets.map((asset) => renderAsset(asset, assets.topic_id)).join("") : '<div class="muted">No imported assets</div>'}
            </div>
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>Exports</h2></div>
            <div class="revision-list" style="margin-top: 12px">
              ${exports.exports.length ? exports.exports.map((item) => `
                <button type="button" class="revision-item" data-action="show-export" data-export-id="${escapeHtml(item.export_id)}">
                  <strong>${escapeHtml(item.export_id)}</strong>
                  <span>${badge(item.publish_readiness_status)}</span>
                  <span class="timestamp">${formatDate(item.created_at)} / ${item.included_file_count} files</span>
                </button>`).join("") : '<div class="muted">No exports</div>'}
            </div>
            ${data.selectedExport ? `
              <div class="info-banner" style="margin-top: 12px">
                <strong>${escapeHtml(data.selectedExport.path)}</strong>
              </div>
              <pre>${escapeHtml(JSON.stringify(data.selectedExport.manifest, null, 2))}</pre>` : ""}
          </div>
        </div>
        <aside>
          <div class="panel">
            <div class="panel-heading">
              <h2>YouTube metadata</h2>
              <button type="button" data-action="save-youtube-metadata">Save</button>
            </div>
            <div class="field-grid" style="margin-top: 12px">
              <label class="full-span">Title
                <input id="youtube-title" data-dirty="true" value="${escapeHtml(youtube.title)}">
              </label>
              <label class="full-span">Description
                <textarea id="youtube-description" data-dirty="true">${escapeHtml(youtube.description)}</textarea>
              </label>
              <label class="full-span">Tags (comma-separated)
                <input id="youtube-tags" data-dirty="true" value="${escapeHtml((youtube.tags || []).join(", "))}">
              </label>
            </div>
          </div>
          <div class="panel">
            <div class="panel-heading">
              <h2>Background music</h2>
              <button type="button" data-action="save-music-metadata">Save</button>
            </div>
            ${musicFields(assets.background_music || {})}
          </div>
        </aside>
      </div>
    </section>`;
}

function renderAsset(asset, topicId) {
  const image = ["scene_image", "thumbnail"].includes(asset.kind);
  const duration = Number(asset.media?.duration_sec);
  const mediaStatus = Number.isFinite(duration) && duration > 0
    ? `Readable / ${formatDuration(duration)}`
    : asset.readable ? "Readable" : "Unreadable";
  return `
    <div class="asset-item">
      <div class="asset-preview">
        ${image ? `<img src="/api/topics/${encodeURIComponent(topicId)}/assets/${encodeURIComponent(asset.asset_id)}/content" alt="">` : escapeHtml(asset.extension)}
      </div>
      <div>
        <strong>${escapeHtml(asset.original_name)}</strong>
        <div class="muted">${escapeHtml(asset.kind)}${asset.scene_id ? ` / ${escapeHtml(asset.scene_id)}` : ""}</div>
        <div class="timestamp">${formatBytes(asset.size_bytes)} / ${shortHash(asset.content_sha256)}</div>
        <div class="timestamp">${escapeHtml(mediaStatus)}</div>
      </div>
      <button class="icon-button compact" type="button" data-action="delete-asset" data-asset-id="${escapeHtml(asset.asset_id)}" title="Delete asset" aria-label="Delete asset">&times;</button>
    </div>`;
}

function musicFields(music) {
  return `
    <div class="field-grid" style="margin-top: 12px">
      ${["title", "artist", "license", "source_url", "notes"].map((field) => `
        <label class="full-span">${field.replaceAll("_", " ")}
          <input id="music-${field.replaceAll("_", "-")}" data-dirty="true" value="${escapeHtml(music[field] || "")}">
        </label>`).join("")}
    </div>`;
}

export function renderSettings(settings) {
  const quality = settings.quality || {};
  const tts = settings.tts || {};
  return `
    <section class="view">
      ${viewHeader("Project Settings", "Validated configuration for this project", `
        <button class="primary" type="button" data-action="save-project-settings">Save settings</button>
      `)}
      ${settings.privacy_migration_required ? '<div class="error-banner"><strong>Legacy remote endpoint is blocked.</strong> Change Text provider to remote_http, review the hostname, check consent, and save before generation.</div>' : ""}
      <div class="settings-section field-grid three">
        <label>Language
          <input id="project-setting-language" data-dirty="true" value="${escapeHtml(settings.language)}">
        </label>
        <label>Channel style
          <input id="project-setting-style" data-dirty="true" value="${escapeHtml(settings.style)}">
        </label>
        <label>Tone
          <input id="project-setting-tone" data-dirty="true" value="${escapeHtml(settings.tone)}">
        </label>
        <label>Target duration (minutes)
          <input id="project-setting-duration" data-dirty="true" type="number" min="1" max="360" value="${escapeHtml(Math.round(settings.target_duration_sec / 60))}">
        </label>
        <label>Text provider
          <select id="project-setting-provider" data-dirty="true">
            ${["mock", "local_http", "remote_http", "openai"].map((value) => `<option value="${value}" ${settings.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select>
        </label>
        <label>Model
          <input id="project-setting-model" data-dirty="true" value="${escapeHtml(settings.model)}">
        </label>
        <label class="full-span">Endpoint
          <input id="project-setting-endpoint" data-dirty="true" value="${escapeHtml(settings.endpoint)}">
        </label>
        <label class="full-span"><input id="project-setting-remote-consent" data-dirty="true" type="checkbox" ${settings.remote_consent ? "checked" : ""} ${["remote_http", "openai"].includes(settings.provider) ? "" : "disabled"}> I understand that prompts and source context will be sent to remote host <strong id="project-remote-host-preview">${escapeHtml(settings.remote_consent_host || "shown in Endpoint")}</strong>.</label>
        <label>Timeout (seconds)
          <input id="project-setting-timeout" data-dirty="true" type="number" min="1" max="3600" value="${escapeHtml(settings.timeout_sec)}">
        </label>
        <label>Retry count
          <input id="project-setting-retries" data-dirty="true" type="number" min="0" max="10" value="${escapeHtml(settings.retry_count)}">
        </label>
        <label>Temperature
          <input id="project-setting-temperature" data-dirty="true" type="number" min="0" max="2" step="0.1" value="${escapeHtml(settings.temperature)}">
        </label>
        <label>Scene mode
          <select id="project-setting-scene-mode" data-dirty="true">
            ${["auto", "fixed"].map((value) => `<option value="${value}" ${settings.scene_mode === value ? "selected" : ""}>${value}</option>`).join("")}
          </select>
        </label>
        <label>Fixed scene count
          <input id="project-setting-fixed-scenes" data-dirty="true" type="number" min="1" max="500" value="${escapeHtml(settings.fixed_scene_count || 1)}" ${settings.scene_mode === "fixed" ? "" : "disabled"}>
        </label>
        <label>Maximum scenes
          <input id="project-setting-max-scenes" data-dirty="true" type="number" min="1" max="500" value="${escapeHtml(settings.max_scenes)}">
        </label>
      </div>
      <div class="settings-section">
        <h2>Text-to-speech defaults</h2>
        <div class="field-grid three">
          <label>Provider<select id="project-tts-provider" data-dirty="true">
            ${["mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${tts.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select></label>
          <label>Model<input id="project-tts-model" data-dirty="true" value="${escapeHtml(tts.model)}"></label>
          <label>Voice ID<input id="project-tts-voice" data-dirty="true" value="${escapeHtml(tts.voice)}"></label>
          <label>Voice name<input id="project-tts-voice-name" data-dirty="true" value="${escapeHtml(tts.voice_name)}"></label>
          <label>Language<input id="project-tts-language" data-dirty="true" value="${escapeHtml(tts.language)}"></label>
          <label>Provider output<input id="project-tts-output-format" data-dirty="true" value="${escapeHtml(tts.output_format)}"></label>
          <label>Sample rate<input id="project-tts-sample-rate" data-dirty="true" type="number" min="8000" max="192000" value="${escapeHtml(tts.sample_rate_hz)}"></label>
          <label>Channels<select id="project-tts-channels" data-dirty="true"><option value="1" ${tts.channels === 1 ? "selected" : ""}>Mono</option><option value="2" ${tts.channels === 2 ? "selected" : ""}>Stereo</option></select></label>
          <label>Final format<select id="project-tts-final-format" data-dirty="true"><option value="aac" ${tts.final_format === "aac" ? "selected" : ""}>AAC</option><option value="wav" ${tts.final_format === "wav" ? "selected" : ""}>WAV</option></select></label>
          <label>AAC bitrate (kbps)<input id="project-tts-bitrate" data-dirty="true" type="number" min="64" max="512" value="${escapeHtml(tts.bitrate_kbps)}"></label>
        </div>
      </div>
      <div class="settings-section">
        <h2>Content quality policy</h2>
        <div class="field-grid three">
          <label>Target audience<input id="quality-target-audience" data-dirty="true" value="${escapeHtml(quality.target_audience)}"></label>
          <label>Style preset
            <select id="quality-style-preset" data-dirty="true">
              ${["science_documentary", "noir_narrative", "educational_explainer", "custom"].map((value) => `<option value="${value}" ${quality.style_preset === value ? "selected" : ""}>${value.replaceAll("_", " ")}</option>`).join("")}
            </select>
          </label>
          <label>Pacing
            <select id="quality-pacing" data-dirty="true">
              ${["slow", "balanced", "fast"].map((value) => `<option value="${value}" ${quality.pacing === value ? "selected" : ""}>${value}</option>`).join("")}
            </select>
          </label>
          <label>Words per minute<input id="quality-wpm" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.words_per_minute)}"></label>
          <label>Minimum scene words<input id="quality-min-scene-words" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.min_scene_words)}"></label>
          <label>Maximum scene words<input id="quality-max-scene-words" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_scene_words)}"></label>
          <label>Duration tolerance (0-1)<input id="quality-duration-tolerance" data-dirty="true" type="number" min="0" max="1" step="0.05" value="${escapeHtml(quality.duration_tolerance_ratio)}"></label>
          <label>Repeated sentence limit<input id="quality-repeated-sentences" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_repeated_sentence_occurrences)}"></label>
          <label>N-gram size<input id="quality-ngram-size" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.repeated_ngram_size)}"></label>
          <label>Repeated n-gram limit<input id="quality-ngram-occurrences" data-dirty="true" type="number" min="1" value="${escapeHtml(quality.max_repeated_ngram_occurrences)}"></label>
          <label>Minimum factual claims / 100 words<input id="quality-factual-density" data-dirty="true" type="number" min="0" step="0.1" value="${escapeHtml(quality.min_factual_claims_per_100_words)}"></label>
          <label><input id="quality-require-hook" data-dirty="true" type="checkbox" ${quality.require_hook ? "checked" : ""}> Require hook</label>
          <label><input id="quality-require-transitions" data-dirty="true" type="checkbox" ${quality.require_transitions ? "checked" : ""}> Require transitions</label>
          <label><input id="quality-require-conclusion" data-dirty="true" type="checkbox" ${quality.require_conclusion ? "checked" : ""}> Require conclusion</label>
          <label><input id="quality-require-cta" data-dirty="true" type="checkbox" ${quality.require_cta ? "checked" : ""}> Require call to action</label>
          <label class="full-span">Prohibited filler (one phrase per line)
            <textarea id="quality-prohibited-filler" data-dirty="true" rows="5">${escapeHtml((quality.prohibited_filler || []).join("\n"))}</textarea>
          </label>
        </div>
      </div>
      <div class="info-banner">Secrets are stored separately and are never returned by this page. Scene mode: ${escapeHtml(settings.scene_mode)}. Maximum scenes: ${escapeHtml(settings.max_scenes)}.</div>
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
      ${viewHeader("Audio", `${selectedCount} scene draft${selectedCount === 1 ? "" : "s"}`, `
        <button type="button" data-action="generate-missing-audio">Generate missing</button>
        <button type="button" data-action="generate-selected-audio">Generate selected</button>
        <button type="button" data-action="regenerate-selected-audio">Regenerate selected</button>
        <button class="primary" type="button" data-action="build-audio-manifest">Build manifest</button>
      `)}
      ${audio.final_script_approved ? "" : '<div class="warning-banner">Approve the final script before generating narration.</div>'}
      <div class="settings-section">
        <div class="panel-heading"><h2>Voice profile</h2><button type="button" data-action="save-audio-profile">Save profile</button></div>
        <div class="field-grid three">
          <label>Provider<select id="audio-provider">
            ${["mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${profile.provider === value ? "selected" : ""}>${value}</option>`).join("")}
          </select></label>
          <label>Model<input id="audio-model" value="${escapeHtml(profile.model || "")}"></label>
          <label>Voice ID<input id="audio-voice" value="${escapeHtml(profile.voice_id || "")}"></label>
          <label>Voice name<input id="audio-voice-name" value="${escapeHtml(profile.voice_name || "")}"></label>
          <label>Language<input id="audio-language" value="${escapeHtml(profile.language || "")}"></label>
          <label>Provider output format<input id="audio-output-format" value="${escapeHtml(profile.output_format || "")}"></label>
          <label>Sample rate<input id="audio-sample-rate" type="number" value="${escapeHtml(profile.sample_rate_hz)}"></label>
          <label>Channels<select id="audio-channels"><option value="1" ${profile.channels === 1 ? "selected" : ""}>Mono</option><option value="2" ${profile.channels === 2 ? "selected" : ""}>Stereo</option></select></label>
          <label>Speed<input id="audio-speed" type="number" min="0.5" max="2" step="0.05" value="${escapeHtml(profile.speed)}"></label>
          <label>Stability<input id="audio-stability" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.stability)}"></label>
          <label>Similarity<input id="audio-similarity" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.similarity_boost)}"></label>
          <label>Style<input id="audio-style" type="number" min="0" max="1" step="0.05" value="${escapeHtml(profile.style)}"></label>
          <label>Target loudness (LUFS)<input id="audio-loudness" type="number" min="-30" max="-8" step="0.5" value="${escapeHtml(profile.loudness_target_lufs)}"></label>
          <label>True peak (dBFS)<input id="audio-true-peak" type="number" min="-6" max="-0.1" step="0.1" value="${escapeHtml(profile.true_peak_dbfs)}"></label>
          <label><input id="audio-speaker-boost" type="checkbox" ${profile.speaker_boost ? "checked" : ""}> Speaker boost</label>
          <label><input id="audio-normalize" type="checkbox" ${profile.normalize_loudness ? "checked" : ""}> Normalize loudness</label>
          <label><input id="audio-trim" type="checkbox" ${profile.trim_silence ? "checked" : ""}> Conservative silence trim</label>
        </div>
        <div class="${diagnostics.ready ? "info-banner" : "warning-banner"}">
          Provider: ${escapeHtml(diagnostics.provider)} / model: ${escapeHtml(diagnostics.model)} / voice: ${escapeHtml(diagnostics.voice)}.<br>
          ${diagnostics.ready ? "Provider is ready." : "Provider is not ready; configure its API key or use manual import."}
          ${diagnostics.endpoint ? `<br>Fixed endpoint: ${escapeHtml(diagnostics.endpoint)}` : ""}
        </div>
      </div>
      <div class="settings-section">
        <div class="panel-heading"><h2>Pronunciation dictionary</h2><div class="toolbar"><button type="button" data-action="add-pronunciation">Add term</button><button type="button" data-action="save-pronunciation">Save dictionary</button></div></div>
        <div class="audio-pronunciation-list">
          ${entries.length ? entries.map((entry, index) => `
            <div class="audio-pronunciation-row" data-pronunciation-index="${index}">
              <input data-pron-field="entry_id" aria-label="Entry ID" value="${escapeHtml(entry.entry_id)}">
              <input data-pron-field="term" aria-label="Term" value="${escapeHtml(entry.term)}">
              <input data-pron-field="replacement" aria-label="Replacement" value="${escapeHtml(entry.replacement)}">
              <input data-pron-field="provider_alias" aria-label="Provider alias" value="${escapeHtml(entry.provider_alias || "")}">
              <input data-pron-field="language" aria-label="Language" value="${escapeHtml(entry.language)}">
              <input data-pron-field="notes" aria-label="Notes" value="${escapeHtml(entry.notes || "")}">
              <label><input data-pron-field="enabled" type="checkbox" ${entry.enabled ? "checked" : ""}> On</label>
              <button class="icon-button compact" type="button" data-action="remove-pronunciation" data-index="${index}" aria-label="Remove pronunciation rule">&times;</button>
            </div>`).join("") : '<div class="muted">No pronunciation entries.</div>'}
        </div>
        <div class="field-grid" style="margin-top: 12px">
          <label>Preview fragment<input id="pronunciation-preview-text" value="${escapeHtml(preview?.text || "")}"></label>
          <label>Effective text<input readonly value="${escapeHtml(preview?.effective_text || "")}"></label>
        </div>
        <button type="button" data-action="preview-pronunciation">Preview replacements</button>
      </div>
      <div class="settings-section">
        <h2>Scene narration</h2>
        <div class="audio-scene-list">
          ${scenes.length ? scenes.map(audioSceneCard).join("") : '<div class="empty-state">No active scenes.</div>'}
        </div>
      </div>
      ${audio.manifest ? `
        <div class="settings-section">
          <div class="panel-heading"><h2>Audio manifest</h2>${badge(audio.manifest.output_format)}</div>
          <div class="metrics">${metric("Segments", audio.manifest.segments.length)}${metric("Duration", formatDuration(audio.manifest.total_duration_sec))}${metric("Sample rate", audio.manifest.sample_rate_hz)}${metric("Channels", audio.manifest.channels)}</div>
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
        <div class="status-row">${badge(approved ? "APPROVED" : (revision?.state || "NOT_GENERATED"))}${scene.stale ? badge("STALE") : ""}${validation ? badge(validation.status) : ""}</div>
      </div>
      <p>${escapeHtml(scene.text || "No approved narration")}</p>
      ${revision ? `
        <audio controls preload="metadata" src="/api/topics/${encodeURIComponent(revision.topic)}/audio/revisions/${encodeURIComponent(revision.audio_revision_id)}/content"></audio>
        <div class="metrics">${metric("Duration", formatDuration(revision.duration_sec))}${metric("Format", revision.audio_format)}${metric("Sample rate", revision.sample_rate_hz)}${metric("Characters", revision.cost_metadata?.character_cost)}${metric("Estimated cost", revision.cost_metadata?.estimated_cost_usd == null ? "-" : `$${revision.cost_metadata.estimated_cost_usd}`)}</div>
        ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        ${validation?.errors?.length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}` : '<div class="muted">No audio revision.</div>'}
      <div class="inline-actions">
        <input id="audio-file-${escapeHtml(scene.scene_id)}" type="file" accept="audio/*,.wav,.mp3,.aac,.m4a,.flac,.opus">
        <button type="button" data-action="replace-scene-audio" data-scene-id="${escapeHtml(scene.scene_id)}">Import replacement</button>
        <button class="primary" type="button" data-action="approve-scene-audio" data-scene-id="${escapeHtml(scene.scene_id)}" ${revision && validation?.valid ? "" : "disabled"}>Approve draft</button>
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
      ${viewHeader("Visuals", `${coverage.covered_scene_count || 0} of ${coverage.active_scene_count || scenes.length} scenes covered`, `
        <button type="button" data-action="generate-visual-prompts">Generate prompts</button>
        <button type="button" data-action="generate-missing-visuals">Generate missing</button>
        <button type="button" data-action="generate-selected-visuals">Generate selected</button>
        <button class="primary" type="button" data-action="build-visual-manifest">Build manifest</button>
      `)}
      ${visuals.final_script_approved ? "" : '<div class="warning-banner">Approve the final script and scene scripts before producing visuals.</div>'}
      <div class="settings-section">
        <div class="panel-heading"><h2>Coverage and provider</h2>${badge(coverage.ready ? "READY" : "INCOMPLETE")}</div>
        <div class="metrics">
          ${metric("Active scenes", coverage.active_scene_count || 0)}
          ${metric("Covered scenes", coverage.covered_scene_count || 0)}
          ${metric("Provider", diagnostics.provider || "mock")}
          ${metric("Model", diagnostics.model || "-")}
        </div>
        <label>Generation provider
          <select id="visual-provider">
            ${(diagnostics.available_providers || ["mock", "manual"]).map((provider) => `<option value="${escapeHtml(provider)}">${escapeHtml(provider)}</option>`).join("")}
          </select>
        </label>
        <div class="${diagnostics.ready ? "info-banner" : "warning-banner"}">
          ${diagnostics.ready ? "Local visual generation is ready." : "Visual generation is not configured."}
          Manual image and video import remains available.
          ${diagnostics.local_http_configured ? " Local HTTP generation is configured." : " Set TOYOUGEN_VISUAL_ENDPOINT to enable the loopback local HTTP adapter."}
        </div>
        <div class="visual-check-list">
          ${(visuals.consistency || []).map((check) => `
            <div class="check-item">
              ${badge(check.status)}
              <strong>${escapeHtml(check.key.replaceAll("_", " "))}</strong>
              <span>${escapeHtml(check.warning || check.note || "No issue detected.")}</span>
            </div>`).join("")}
        </div>
      </div>
      ${visualEventPlanSection(visuals.visual_event_plan || {})}
      <div class="settings-section">
        <h2>Scene visual browser</h2>
        <div class="visual-scene-list">
          ${scenes.length ? scenes.map((scene) => visualSceneCard(
            visuals.topic,
            scene,
            promptPreviews[scene.scene_id],
          )).join("") : '<div class="empty-state">No active scenes.</div>'}
        </div>
      </div>
      ${thumbnailSection(
        visuals.topic,
        thumbnail,
        visuals.thumbnail_hypotheses || {},
      )}
      ${visuals.manifest ? `
        <div class="settings-section">
          <div class="panel-heading"><h2>Visual asset manifest</h2>${badge(visuals.manifest.coverage_ready ? "READY" : "INCOMPLETE")}</div>
          <div class="metrics">
            ${metric("Slots", visuals.manifest.slots?.length || 0)}
            ${metric("Approved assets", visuals.manifest.assets?.length || 0)}
            ${metric("Thumbnail", visuals.manifest.thumbnail_revision_id ? "approved" : "missing")}
          </div>
        </div>` : ""}
    </section>`;
}

function visualEventPlanSection(plan) {
  if (!plan.available) {
    return `
      <div class="settings-section">
        <div class="panel-heading"><h2>Beat-level visual event plan</h2>${badge("UNAVAILABLE")}</div>
        <div class="warning-banner">${escapeHtml(plan.reason || "Approve a beat-level scene plan first.")}</div>
      </div>`;
  }
  const metrics = plan.metrics || {};
  const events = plan.events || [];
  const visibleEvents = events.slice(0, 80);
  const measured = (value) => value == null ? "not measured" : value;
  return `
    <div class="settings-section">
      <div class="panel-heading">
        <h2>Beat-level visual event plan</h2>${badge(plan.automated_summary || "REVIEW_REQUIRED")}
      </div>
      <div class="info-banner">
        Cadence and diversity are structural indicators only. They do not certify artistic quality; a human editor must review every event and composed frame.
      </div>
      <div class="metrics">
        ${metric("Events", metrics.event_count || 0)}
        ${metric("Average cadence", `${measured(metrics.average_visual_event_cadence_sec)} s`)}
        ${metric("Maximum static hold", `${measured(metrics.maximum_static_duration_sec)} s`)}
        ${metric("Beat coverage", metrics.planned_beat_coverage_rate)}
        ${metric("Asset coverage", metrics.asset_beat_coverage_rate)}
        ${metric("Diversity score", metrics.diversity_score)}
        ${metric("Perceptual duplicates", measured(metrics.perceptual_duplicate_rate))}
        ${metric("Subtitle conflicts", measured(metrics.subtitle_safe_area_conflict_rate))}
        ${metric("Crop compatibility", measured(metrics.crop_compatibility_rate))}
      </div>
      ${(plan.blockers || []).length ? `<div class="error-banner">${plan.blockers.map(escapeHtml).join("<br>")}</div>` : ""}
      ${(plan.warnings || []).length ? `<div class="warning-banner">${plan.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
      <details>
        <summary>Transparent diversity components and formula</summary>
        <code class="mono">${escapeHtml(JSON.stringify(metrics.diversity_components || {}))}</code>
        <p class="muted">${escapeHtml(metrics.diversity_formula || "No formula recorded.")}</p>
      </details>
      <div class="check-list">
        ${visibleEvents.map((event) => `
          <div class="check-item">
            <div class="status-row">
              <strong>${escapeHtml(event.event_id)}</strong>
              ${badge(event.intent)}${badge(event.visual_type)}
            </div>
            <span>${escapeHtml(event.start_sec)}-${escapeHtml(event.end_sec)} s / ${escapeHtml(event.beat_id)}</span>
            <span>${escapeHtml(event.description)}</span>
            <span class="muted">${escapeHtml(event.event_purpose)} Asset, subtitle-safe area, and crop compatibility remain subject to review.</span>
          </div>`).join("")}
      </div>
      ${events.length > visibleEvents.length ? `<div class="info-banner">Showing the first ${visibleEvents.length} of ${events.length} planned events.</div>` : ""}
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
        <div class="status-row">${badge(scene.slots.primary.coverage_ready ? "COVERED" : "MISSING")}${scene.prompt_stale ? badge("STALE PROMPT") : ""}</div>
      </div>
      <details class="visual-prompt-editor" ${prompt.prompt_revision_id ? "" : "open"}>
        <summary>Visual prompt ${prompt.prompt_revision_id ? `&mdash; ${escapeHtml(prompt.prompt_revision_id)}` : "&mdash; not generated"}</summary>
        <div class="field-grid three">
          ${visualPromptField("description", "Scene description", prompt.description, true)}
          ${visualPromptField("subject", "Subject", prompt.subject)}
          ${visualPromptField("environment", "Environment", prompt.environment)}
          ${visualPromptField("composition", "Composition", prompt.composition)}
          ${visualPromptField("camera", "Camera", prompt.camera)}
          ${visualPromptField("lighting", "Lighting", prompt.lighting)}
          ${visualPromptField("style", "Style", prompt.style)}
          ${visualPromptField("aspect_ratio", "Aspect ratio", prompt.aspect_ratio || "16:9")}
          ${visualPromptField("channel_preset", "Channel preset", prompt.channel_preset)}
          ${visualPromptField("negative_prompt", "Negative prompt", prompt.negative_prompt, true)}
          ${visualPromptField("consistency_notes", "Consistency notes", prompt.consistency_notes, true)}
          ${visualPromptField("provider", "Provider", prompt.provider || "mock")}
          ${visualPromptField("model", "Model", prompt.model || "mock-visual-v1")}
          <label>Seed<input data-visual-prompt-field="seed" type="number" min="0" value="${escapeHtml(prompt.seed ?? "")}"></label>
        </div>
        <div class="inline-actions">
          <button type="button" data-action="preview-visual-prompt" data-scene-id="${escapeHtml(scene.scene_id)}">Preview prompt</button>
          <button type="button" data-action="save-visual-prompt" data-scene-id="${escapeHtml(scene.scene_id)}">Save new revision</button>
        </div>
        <div class="info-banner">${escapeHtml(preview?.rendered_prompt || scene.prompt_preview || "Generate or preview a prompt to inspect the effective request.")}</div>
      </details>
      <div class="visual-slot-grid">
        ${["primary", "secondary", "detail", "transition"].map((kind) => visualSlotCard(topic, scene, kind)).join("")}
      </div>
    </article>`;
}

function visualPromptField(name, label, value, multiline = false) {
  const content = escapeHtml(value || "");
  return `<label class="${multiline ? "full-span" : ""}">${label}${multiline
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
        <strong>${escapeHtml(slotKind)}${slot.required ? " *" : ""}</strong>
        <div class="status-row">${badge(approved ? "APPROVED" : (revision ? "DRAFT" : "EMPTY"))}${validation ? badge(validation.status) : ""}${slot.stale ? badge("STALE") : ""}</div>
      </div>
      ${revision ? `
        <img class="visual-preview" src="/api/topics/${encodeURIComponent(topic)}/visuals/revisions/${encodeURIComponent(revision.asset_revision_id)}/preview" alt="${escapeHtml(scene.title)} ${escapeHtml(slotKind)} preview">
        <div class="metrics compact-metrics">
          ${metric("Type", revision.media_type)}
          ${metric("Dimensions", `${revision.width}x${revision.height}`)}
          ${metric("Ratio", revision.aspect_ratio)}
          ${metric("Source", revision.source_type)}
        </div>
        <div class="timestamp">License: ${escapeHtml(license.license_name || "not documented")}${license.author ? ` / ${escapeHtml(license.author)}` : ""}</div>
        ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        ${validation?.errors?.length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}` : '<div class="visual-placeholder">No active asset</div>'}
      <div class="visual-import-fields">
        <label>Image or video<input id="visual-file-${escapeHtml(prefix)}" type="file" accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm"></label>
        <label>License<input id="visual-license-${escapeHtml(prefix)}" placeholder="Owned / CC BY / custom" value="${escapeHtml(license.license_name || "")}"></label>
        <label>Author<input id="visual-author-${escapeHtml(prefix)}" value="${escapeHtml(license.author || "")}"></label>
        <label>Source URL<input id="visual-url-${escapeHtml(prefix)}" value="${escapeHtml(license.source_url || "")}"></label>
        <label class="full-span">Usage notes<input id="visual-notes-${escapeHtml(prefix)}" value="${escapeHtml(license.usage_notes || "")}"></label>
      </div>
      <div class="inline-actions">
        <button type="button" data-action="import-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}">Import / replace</button>
        <button class="primary" type="button" data-action="approve-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}" ${revision && validation?.valid && !slot.stale ? "" : "disabled"}>Approve</button>
        <button class="danger" type="button" data-action="detach-scene-visual" data-scene-id="${escapeHtml(scene.scene_id)}" data-slot-kind="${escapeHtml(slotKind)}" data-approved="${approved ? "true" : "false"}" ${revision ? "" : "disabled"}>Remove from slot</button>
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
      <div class="panel-heading"><h2>Thumbnail</h2>${badge(thumbnail.approval_state || "DRAFT")}</div>
      <div class="thumbnail-layout">
        <div>
          ${revision ? `<img class="thumbnail-preview" src="/api/topics/${encodeURIComponent(topic)}/visuals/thumbnail/${encodeURIComponent(revision.thumbnail_revision_id)}/preview" alt="Thumbnail preview">` : '<div class="visual-placeholder thumbnail-placeholder">No thumbnail revision</div>'}
          ${revision ? `<div class="metrics">${metric("Dimensions", `${revision.width}x${revision.height}`)}${metric("Ratio", revision.aspect_ratio)}${metric("Size", formatBytes(revision.size_bytes))}</div>` : ""}
          ${validation?.warnings?.length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
        </div>
        <div class="field-grid">
          <label class="full-span">Thumbnail prompt<textarea id="thumbnail-prompt" rows="4">${escapeHtml(revision?.prompt || "")}</textarea></label>
          <label>Safe left<input id="thumbnail-safe-left" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.left)}"></label>
          <label>Safe top<input id="thumbnail-safe-top" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.top)}"></label>
          <label>Safe right<input id="thumbnail-safe-right" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.right)}"></label>
          <label>Safe bottom<input id="thumbnail-safe-bottom" type="number" min="0" max="1" step="0.01" value="${escapeHtml(safe.bottom)}"></label>
          <label>Thumbnail file<input id="thumbnail-file" type="file" accept="image/png,image/jpeg,image/webp"></label>
          <label>License<input id="thumbnail-license" value="${escapeHtml(license.license_name || "")}"></label>
          <label>Author<input id="thumbnail-author" value="${escapeHtml(license.author || "")}"></label>
          <label>Source URL<input id="thumbnail-url" value="${escapeHtml(license.source_url || "")}"></label>
          <label class="full-span">Usage notes<input id="thumbnail-notes" value="${escapeHtml(license.usage_notes || "")}"></label>
          <div class="inline-actions full-span">
            <button type="button" data-action="generate-thumbnail">Generate local</button>
            <button type="button" data-action="import-thumbnail">Import</button>
            <button class="primary" type="button" data-action="approve-thumbnail" ${revision && validation?.valid ? "" : "disabled"}>Approve</button>
          </div>
        </div>
      </div>
      ${thumbnailHypothesesReview(hypotheses)}
    </div>`;
}

function thumbnailHypothesesReview(value) {
  if (!value.available) {
    return `<div class="warning-banner">${escapeHtml(value.reason || "Approve a StoryPlan before title and thumbnail review.")}</div>`;
  }
  const hypotheses = value.hypotheses || [];
  const saved = value.promise_review?.review || null;
  return `
    <div class="panel-heading" style="margin-top: 18px">
      <h3>Title and thumbnail hypotheses</h3>${badge(value.automated_summary || "REVIEW_REQUIRED")}
    </div>
    <div class="info-banner">
      Lexical signals do not certify honesty or audience fit. Select one hypothesis only after a human promise-alignment review.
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
          <span>Thumbnail text: ${escapeHtml(hypothesis.thumbnail_text)}</span>
          <span>${escapeHtml(hypothesis.thumbnail_concept)}</span>
          <span class="muted">${escapeHtml(hypothesis.promise_alignment_basis)}</span>
          <span class="muted">Boundary: ${escapeHtml(hypothesis.evidence_boundary)}</span>
          <span class="muted">Risk: ${escapeHtml(hypothesis.misleading_risk)}</span>
        </label>`).join("")}
    </div>
    ${saved ? `<div class="info-banner">Latest decision: <strong>${escapeHtml(saved.decision)}</strong> for ${escapeHtml(saved.selected_hypothesis_id)} by ${escapeHtml(saved.operator_id)}.${value.promise_review?.stale ? " This review is stale." : ""}</div>` : ""}
    <div class="check-list">
      ${(value.review_checklist || []).map((checkId) => `
        <label class="check-item">
          <input type="checkbox" class="thumbnail-promise-check"
                 data-check-id="${escapeHtml(checkId)}">
          <span>I reviewed ${escapeHtml(checkId.replaceAll("_", " "))}</span>
        </label>`).join("")}
    </div>
    <div class="field-grid" style="margin-top: 12px">
      <label>Operator identifier
        <input id="thumbnail-review-operator" autocomplete="username">
      </label>
      <label>Decision
        <select id="thumbnail-review-decision">
          <option value="REVISIONS_REQUIRED">Revisions required</option>
          <option value="APPROVED">Promise aligned</option>
        </select>
      </label>
      <label class="full-span">Review notes
        <textarea id="thumbnail-review-notes" rows="3" placeholder="Record promise alignment, evidence boundary, and misleading risk."></textarea>
      </label>
      <button type="button" data-action="save-thumbnail-promise-review">Record promise review</button>
    </div>`;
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
    ? `${formatDuration(readiness.estimated_duration_sec)} estimated / ${readiness.scene_count} scenes`
    : "Local MP4 assembly";
  return `
    <section class="view wide">
      ${viewHeader("Render", estimate, `
        <button type="button" data-action="preview-render-plan" ${readiness.plan_ready ? "" : "disabled"}>Preview plan</button>
        <button class="primary" type="button" data-action="start-render" ${readiness.ready && !active ? "" : "disabled"}>Start render</button>
      `)}
      <div class="status-row" style="margin-bottom: 14px">
        ${badge(readiness.ready ? "READY" : "BLOCKED")}
        <span class="muted">FFmpeg ${readiness.tools_ready ? "available" : "unavailable"}</span>
      </div>
      ${(readiness.blockers || []).length ? `<div class="warning-banner">${readiness.blockers.map(escapeHtml).join("<br>")}</div>` : ""}
      <div class="render-layout">
        <div>
          <div class="settings-section">
            <div class="panel-heading"><h2>Render profile</h2>${badge(profile.aspect_ratio || "16:9")}</div>
            <div class="field-grid three">
              <label>Profile<select id="render-profile">
                ${(rendering.profiles || []).map((item) => `<option value="${escapeHtml(item.profile_id)}">${escapeHtml(item.profile_id)} / ${item.width}x${item.height}</option>`).join("")}
              </select></label>
              <label>FPS<input id="render-fps" type="number" min="1" max="120" step="1" value="${escapeHtml(profile.fps || 30)}"></label>
              <label>Motion<select id="render-motion">${["static", "slow_zoom", "slow_pan"].map((item) => `<option value="${item}" ${defaults.motion_preset === item ? "selected" : ""}>${item}</option>`).join("")}</select></label>
              <label>Transition<select id="render-transition">${["none", "crossfade"].map((item) => `<option value="${item}" ${defaults.transition === item ? "selected" : ""}>${item}</option>`).join("")}</select></label>
              <label>Transition duration<input id="render-transition-duration" type="number" min="0" max="3" step="0.05" value="${escapeHtml(defaults.transition_duration_sec ?? 0.35)}"></label>
              <label>Background music<select id="render-music"><option value="">No music</option>${musicAssets.map((asset) => `<option value="${escapeHtml(asset.asset_id)}">${escapeHtml(asset.original_name)}</option>`).join("")}</select></label>
              <label>Music volume<input id="render-music-volume" type="number" min="0" max="1" step="0.01" value="${escapeHtml(defaults.music_volume ?? 0.12)}"></label>
              <label>Ducking (dB)<input id="render-ducking" type="number" min="-40" max="0" step="1" value="${escapeHtml(defaults.ducking_db ?? -12)}"></label>
              <label>Audio fade (seconds)<input id="render-audio-fade" type="number" min="0" max="10" step="0.1" value="${escapeHtml(defaults.audio_fade_sec ?? 0.5)}"></label>
              <label><input id="render-embed-subtitles" type="checkbox" ${defaults.embed_subtitle_track !== false ? "checked" : ""}> Embed subtitle track</label>
              <label><input id="render-burn-subtitles" type="checkbox" ${defaults.burn_subtitles ? "checked" : ""}> Burn in subtitles</label>
              <label><input id="render-placeholder" type="checkbox"> Explicit placeholder mode</label>
            </div>
            <div class="info-banner">Placeholder mode uses a visible slate and never inserts silent black frames. Approved source files are preserved.</div>
          </div>
          ${active ? renderActiveRender(active) : ""}
          ${current ? `
            <div class="settings-section">
              <div class="panel-heading"><h2>Validated output</h2>${badge(current.validation_state)}</div>
              <video class="render-preview" controls preload="metadata" src="/api/topics/${encodeURIComponent(rendering.topic)}/render/video/content"></video>
              <div class="metrics compact-metrics">
                ${metric("Duration", formatDuration(current.duration_sec))}
                ${metric("Resolution", `${current.width}x${current.height}`)}
                ${metric("FPS", current.frame_rate)}
                ${metric("Codecs", `${current.video_codec} / ${current.audio_codec}`)}
                ${metric("Size", formatBytes(current.output_size_bytes))}
                ${metric("SHA-256", shortHash(current.output_sha256))}
              </div>
              <div class="inline-actions">
                <a href="/api/topics/${encodeURIComponent(rendering.topic)}/render/video/content" target="_blank" rel="noopener">Open output</a>
                <a href="/api/topics/${encodeURIComponent(rendering.topic)}/render/subtitles/content" target="_blank" rel="noopener">Open SRT</a>
              </div>
            </div>` : ""}
          ${validation ? renderMediaValidation(validation) : ""}
        </div>
        <aside>
          ${planPreview ? `
            <div class="panel">
              <div class="panel-heading"><h2>Plan preview</h2>${badge("DETERMINISTIC")}</div>
              <div class="metrics">${metric("Scenes", planPreview.scenes?.length || 0)}${metric("Duration", formatDuration(planPreview.total_duration_sec))}</div>
              <div class="timestamp mono">${escapeHtml(planPreview.plan_id)} / ${shortHash(planPreview.plan_sha256)}</div>
            </div>` : ""}
          <div class="panel">
            <div class="panel-heading"><h2>Render history</h2>${badge(`${rendering.video_revisions?.length || 0}`)}</div>
            <div class="revision-list" style="margin-top: 12px">
              ${(rendering.video_revisions || []).slice().reverse().map((revision) => `
                <div class="revision-item">
                  <div class="status-row"><strong class="mono">${escapeHtml(revision.video_revision_id)}</strong>${badge(revision.validation_state)}</div>
                  <span class="timestamp">${formatDate(revision.created_at)} / ${formatDuration(revision.duration_sec)}</span>
                  <a href="/api/topics/${encodeURIComponent(rendering.topic)}/render/video/${encodeURIComponent(revision.video_revision_id)}/content" target="_blank" rel="noopener">Open revision</a>
                </div>`).join("") || '<div class="muted">No render revisions</div>'}
            </div>
            ${blockers.length ? `
              <div class="revision-list" style="margin-top: 14px">
                ${blockers.map((item) => `
                  <div class="revision-item">
                    <div class="status-row">
                      <strong>${escapeHtml(item.code)}</strong>
                      ${badge(item.severity)}
                    </div>
                    <span>${escapeHtml(item.message)}</span>
                    <span class="muted">${escapeHtml(item.remediation)}</span>
                  </div>`).join("")}
              </div>` : ""}
            ${warningBlockers.length && !hardBlockers.length ? `
              <div class="info-banner" style="margin-top: 14px">
                Warnings require an explicit, revision-bound editorial approval.
              </div>
              <div class="field-grid" style="margin-top: 12px">
                <label>Operator identifier
                  <input id="export-override-operator" autocomplete="username"
                         placeholder="editor@example.com">
                </label>
                <label class="full-span">Approval reason
                  <textarea id="export-override-reason" rows="3"
                            placeholder="Explain why these warnings are acceptable for this export."></textarea>
                </label>
              </div>` : ""}
          </div>
          <div class="panel">
            <div class="panel-heading"><h2>Jobs and logs</h2>${badge(jobs.length)}</div>
            <div class="render-job-list">
              ${jobs.map(renderJobSummary).join("") || '<div class="muted">No render jobs</div>'}
            </div>
            ${selectedLog ? `<pre class="render-log">${escapeHtml(selectedLog.log || "Log is empty.")}</pre>` : ""}
          </div>
        </aside>
      </div>
    </section>`;
}

function renderActiveRender(job) {
  const percent = Math.round(Number(job.progress || 0) * 100);
  return `
    <div class="settings-section">
      <div class="panel-heading"><h2>Active render</h2>${badge(job.status)}</div>
      <progress max="100" value="${percent}">${percent}%</progress>
      <div class="status-row"><strong>${percent}%</strong><span>${escapeHtml(job.current_stage || "finalizing")}</span></div>
      <div class="inline-actions">
        <button type="button" data-action="show-render-log" data-job-id="${escapeHtml(job.job_id)}">Logs</button>
        <button type="button" data-action="cancel-render-job" data-job-id="${escapeHtml(job.job_id)}" ${job.status === "cancelling" ? "disabled" : ""}>Cancel</button>
      </div>
    </div>`;
}

function renderJobSummary(job) {
  const active = ["queued", "running", "cancelling"].includes(job.status);
  return `
    <div class="render-job-item">
      <div class="status-row"><strong class="mono">${escapeHtml(job.job_id)}</strong>${badge(job.status)}</div>
      <div class="timestamp">${Math.round(Number(job.progress || 0) * 100)}% / ${formatDate(job.created_at)}</div>
      ${job.error ? `<div class="error-banner">${escapeHtml(job.error)}</div>` : ""}
      <div class="inline-actions">
        <button type="button" data-action="show-render-log" data-job-id="${escapeHtml(job.job_id)}">Logs</button>
        ${active ? `<button type="button" data-action="cancel-render-job" data-job-id="${escapeHtml(job.job_id)}" ${job.status === "cancelling" ? "disabled" : ""}>Cancel</button>` : ""}
      </div>
    </div>`;
}

function renderMediaValidation(validation) {
  const checks = Object.entries(validation.checks || {});
  return `
    <div class="settings-section">
      <div class="panel-heading"><h2>Media validation</h2>${badge(validation.status)}</div>
      <div class="check-list">
        ${checks.map(([key, passed]) => `<div class="check-item"><strong>${escapeHtml(key.replaceAll("_", " "))}</strong><span>${passed ? "Verified" : "Failed"}</span>${badge(passed ? "PASS" : "FAIL")}</div>`).join("")}
      </div>
      ${(validation.errors || []).length ? `<div class="error-banner">${validation.errors.map(escapeHtml).join("<br>")}</div>` : ""}
      ${(validation.warnings || []).length ? `<div class="warning-banner">${validation.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    </div>`;
}

function contentQualityDetails(summary) {
  if (!summary.available) return '<div class="empty-state">No content quality report</div>';
  const metrics = summary.metrics || {};
  const evidence = summary.evidence || [];
  const rubric = summary.editorial_rubric || {};
  const rubricDimensions = rubric.dimensions || [];
  const sourceAnchors = summary.source_anchors || [];
  const editorialReview = summary.editorial_review || {};
  const savedReview = editorialReview.review || null;
  return `
    <div class="metrics" style="margin-top: 14px">
      ${metric("Words", metrics.word_count)}
      ${metric("Scenes", metrics.scene_count)}
      ${metric("Duration", formatDuration(metrics.estimated_duration_sec))}
      ${metric("Target", formatDuration(metrics.target_duration_sec))}
      ${metric("Repeated sentences", metrics.repeated_sentence_count)}
      ${metric("Repeated n-grams", metrics.repeated_ngram_count)}
      ${metric("Unsupported claims", metrics.unsupported_claim_count)}
      ${metric("Contradictions", metrics.contradicted_claim_count)}
      ${metric("Source anchors", sourceAnchors.length)}
    </div>
    ${summary.stale ? `<div class="warning-banner">Report is bound to an older revision: ${escapeHtml(summary.stale_reason)}</div>` : ""}
    ${(summary.blockers || []).length ? `<div class="error-banner"><strong>Blockers</strong><br>${summary.blockers.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.warnings || []).length ? `<div class="warning-banner"><strong>Warnings</strong><br>${summary.warnings.map(escapeHtml).join("<br>")}</div>` : ""}
    ${(summary.recommendations || []).length ? `<div class="info-banner"><strong>Recommendations</strong><br>${summary.recommendations.map(escapeHtml).join("<br>")}</div>` : ""}
    ${rubricDimensions.length ? `
      <div class="panel-heading" style="margin-top: 18px">
        <h3>Editorial rubric</h3>${badge(rubric.automated_summary || "REVIEW_REQUIRED")}
      </div>
      <div class="info-banner">
        Automated indicators do not certify artistic quality. Human editorial review is required for every dimension.
      </div>
      <div class="check-list">
        ${rubricDimensions.map((dimension) => `
          <div class="check-item">
            <div class="status-row">
              <strong>${escapeHtml(dimension.dimension_id.replaceAll("_", " "))}</strong>
              ${badge(dimension.status)}
            </div>
            <span>${escapeHtml(dimension.explanation)}</span>
            <span class="muted">${escapeHtml(dimension.remediation)}</span>
            <code class="mono">${escapeHtml(JSON.stringify(dimension.measured_evidence || {}))}</code>
          </div>`).join("")}
      </div>
      ${(rubric.limitations || []).length ? `<div class="warning-banner">${rubric.limitations.map(escapeHtml).join("<br>")}</div>` : ""}
      ${savedReview ? `
        <div class="info-banner">
          Latest human decision: <strong>${escapeHtml(savedReview.decision)}</strong>
          by ${escapeHtml(savedReview.operator_id)} on ${formatDate(savedReview.created_at)}.
          ${editorialReview.stale ? "This review belongs to an older script revision." : ""}
        </div>` : ""}
      ${!summary.stale ? `
        <div class="settings-section">
          <h3>Human editorial checklist</h3>
          <p class="muted">A decision records human judgment; it does not change automated evidence or blockers.</p>
          <div class="check-list">
            ${rubricDimensions.map((dimension) => `
              <label class="check-item">
                <input type="checkbox" class="editorial-check"
                       data-dimension-id="${escapeHtml(dimension.dimension_id)}">
                <span>I reviewed ${escapeHtml(dimension.dimension_id.replaceAll("_", " "))}</span>
              </label>`).join("")}
          </div>
          <div class="field-grid" style="margin-top: 12px">
            <label>Operator identifier
              <input id="editorial-review-operator" autocomplete="username">
            </label>
            <label>Decision
              <select id="editorial-review-decision">
                <option value="REVISIONS_REQUIRED">Revisions required</option>
                <option value="APPROVED">Editorially approved</option>
              </select>
            </label>
            <label class="full-span">Review notes
              <textarea id="editorial-review-notes" rows="3"
                        placeholder="Record the editorial reasoning and remaining limitations."></textarea>
            </label>
          </div>
          <button type="button" data-action="save-editorial-review">Record editorial review</button>
        </div>` : ""}` : ""}
    ${(summary.unresolved_claims || []).length ? `
      <div class="panel-heading" style="margin-top: 18px"><h3>Unresolved claims</h3></div>
      <div class="check-list">
        ${summary.unresolved_claims.map((claim) => `
          <div class="check-item">
            <strong>${escapeHtml(claim.support_type)}</strong>
            <span>${escapeHtml(claim.claim)}</span>
            <span>${escapeHtml(Math.round((claim.confidence || 0) * 100))}%</span>
          </div>`).join("")}
      </div>` : ""}
    ${evidence.length ? `
      <div class="panel-heading" style="margin-top: 18px"><h3>Claim evidence</h3></div>
      <div class="evidence-list">
        ${evidence.map((result) => `
          <article class="evidence-item">
            <div class="status-row"><strong>${escapeHtml(result.claim)}</strong>${badge(result.support_type)}</div>
            <div class="timestamp">Confidence ${escapeHtml(Math.round((result.confidence || 0) * 100))}% / contradiction ${escapeHtml(result.contradiction_state)}</div>
            ${(result.evidence || []).map((item) => `
              <p><span class="mono">${escapeHtml(item.source_id)}</span> ${escapeHtml(item.source_excerpt || item.snippet)} (${escapeHtml(item.trust)})</p>
            `).join("") || '<p class="muted">No local evidence excerpt.</p>'}
          </article>`).join("")}
      </div>` : ""}
    <div class="timestamp">Revision ${escapeHtml(summary.revision_id || "-")} / ${formatDate(summary.created_at)}</div>`;
}

export function renderDoctor(diagnostics, recovery, logs = null) {
  const issues = recovery?.issues || [];
  const migrationRequired = diagnostics.release?.status === "MIGRATION_REQUIRED";
  return `
    <section class="view wide">
      ${viewHeader("Doctor & Recovery", "First-run checks and reversible recovery", `
        <button type="button" data-action="run-diagnostics">Run again</button>
        <button type="button" data-action="export-support-bundle">Export support bundle</button>
        <button type="button" data-action="open-global" data-view="app_settings">Open Settings</button>
      `)}
      ${diagnostics.first_run || migrationRequired
        ? firstRunGuide(diagnostics, migrationRequired)
        : ""}
      <div class="badge-row" style="margin-bottom: 12px">${badge(diagnostics.status)}</div>
      <div class="diagnostic-list">
        ${diagnostics.checks.map((check) => `
          <article class="diagnostic-item">
            <div class="status-row"><strong>${escapeHtml(check.label)}</strong>${badge(check.status)}</div>
            <p>${escapeHtml(check.message)}</p>
            ${check.status === "PASS" ? "" : `<p class="muted">Action: ${escapeHtml(check.action)}</p>`}
          </article>`).join("")}
      </div>
      <div class="panel-heading" style="margin-top: 22px">
        <h2>Recent redacted logs</h2>
        <span class="muted">${escapeHtml(logs?.log_root || "No log root")}</span>
      </div>
      <div class="diagnostic-list">
        ${(logs?.entries || []).length ? logs.entries.map((entry) => `
          <details class="diagnostic-item">
            <summary>${escapeHtml(entry.source)} / ${escapeHtml(entry.size_bytes)} bytes</summary>
            <pre>${escapeHtml((entry.lines || []).slice(-40).join("\n") || "No log lines")}</pre>
          </details>`).join("") : '<div class="panel empty-state">No logs have been written yet.</div>'}
      </div>
      <div class="panel-heading" style="margin-top: 22px">
        <h2>Project recovery</h2>
        <div class="inline-actions">
          <span>${escapeHtml(recovery.status)} / ${issues.length} issue${issues.length === 1 ? "" : "s"}</span>
          <button type="button" data-action="rebuild-registry">Rebuild registry</button>
        </div>
      </div>
      <div class="recovery-list">
        ${issues.length ? issues.map((issue) => `
          <article class="recovery-item">
            <div class="status-row"><strong>${escapeHtml(issue.type.replaceAll("_", " "))}</strong>${badge(issue.severity)}</div>
            <p>${escapeHtml(issue.topic_id || "System")} — ${escapeHtml(issue.message)}</p>
            <div class="inline-actions">
              ${issue.actions.includes("repair") ? `<button type="button" data-action="repair-issue" data-issue-id="${escapeHtml(issue.issue_id)}">Repair</button>` : ""}
              ${issue.actions.includes("detach") ? `<button type="button" data-action="detach-project" data-topic-id="${escapeHtml(issue.topic_id)}">Detach</button>` : ""}
              ${issue.actions.includes("archive") ? `<button type="button" data-action="archive-issue" data-issue-id="${escapeHtml(issue.issue_id)}">Archive affected state</button>` : ""}
              ${issue.actions.includes("restore_backup") ? '<button type="button" data-action="open-global" data-view="backups">Restore backup</button>' : ""}
              ${issue.actions.includes("delete_safely") ? `<button class="danger" type="button" data-action="safe-delete-project" data-topic-id="${escapeHtml(issue.topic_id)}">Move to recovery trash</button>` : ""}
            </div>
          </article>`).join("") : '<div class="panel empty-state">No recovery issues detected.</div>'}
      </div>
      ${(recovery.recovery_moves || []).length ? `
        <div class="panel-heading" style="margin-top: 22px"><h2>Recoverable moves</h2></div>
        <div class="recovery-list">
          ${recovery.recovery_moves.filter((move) => !move.restored_at).map((move) => `
            <article class="recovery-item">
              <strong>${escapeHtml(move.move_id)}</strong>
              <p>${escapeHtml(move.mode)} / ${escapeHtml(move.topic_id)}</p>
              <button type="button" data-action="restore-recovery-move" data-move-id="${escapeHtml(move.move_id)}">Restore</button>
            </article>`).join("")}
        </div>` : ""}
    </section>`;
}

function firstRunGuide(diagnostics, migrationRequired) {
  const schemaBlocked = !diagnostics.release;
  return `
    <section class="setup-guide" aria-labelledby="setup-guide-title">
      <div>
        <div class="eyebrow">Guided setup</div>
        <h2 id="setup-guide-title">Prepare this local workspace</h2>
        <p>Complete these reversible steps before normal production work.</p>
      </div>
      <ol class="setup-steps">
        <li class="setup-step">
          <div>${badge(schemaBlocked ? "BLOCKED" : (migrationRequired ? "ACTION REQUIRED" : "READY"))}</div>
          <div>
            <strong>1. Confirm the data schema</strong>
            <p>${schemaBlocked
              ? "Release compatibility could not be established. Follow the failed Doctor check before opening project data."
              : migrationRequired
              ? `Runtime schema ${escapeHtml(diagnostics.release?.runtime_schema_version || "not initialized")} must be migrated to ${escapeHtml(diagnostics.release?.data_schema_version || "current")}. Existing projects are backed up first.`
              : "The runtime schema is compatible with this application release."}</p>
          </div>
          ${migrationRequired
            ? '<button class="primary" type="button" data-action="run-migration">Back up and migrate</button>'
            : ""}
        </li>
        <li class="setup-step">
          <div>${badge(diagnostics.first_run ? "ACTION REQUIRED" : "READY")}</div>
          <div>
            <strong>2. Review local settings</strong>
            <p>Confirm storage folders, offline providers, FFmpeg, and media limits. Secrets stay redacted.</p>
          </div>
          <button type="button" data-action="open-global" data-view="app_settings">Open Settings</button>
        </li>
        <li class="setup-step">
          <div>${badge("NEXT")}</div>
          <div>
            <strong>3. Create or open a project</strong>
            <p>Doctor will remain available for diagnostics, recovery, backups, and support logs.</p>
          </div>
          <button type="button" data-action="show-projects">Open Projects</button>
        </li>
      </ol>
    </section>`;
}

export function renderAppSettings(snapshot, qualification = null) {
  const settings = snapshot.settings;
  const secrets = snapshot.secret_status;
  const secretStore = snapshot.secret_store || {};
  const privacy = snapshot.provider_privacy || {};
  const pricing = snapshot.pricing || {};
  return `
    <section class="view wide">
      ${viewHeader("Application Settings", "Local defaults; secrets remain redacted", `
        <button class="primary" type="button" data-action="save-app-settings">Save settings</button>
      `)}
      ${privacy.migration_required ? '<div class="error-banner"><strong>Legacy remote endpoint is blocked.</strong> Change Provider to remote_http, review the hostname, check consent, and save before generation.</div>' : ""}
      <div class="settings-section">
        <h2>Runtime directories</h2>
        <div class="field-grid">
          ${[
            ["data_dir", "Data directory"],
            ["output_dir", "Output directory"],
            ["export_dir", "Export directory"],
            ["backup_dir", "Backup directory"],
          ].map(([field, label]) => `<label>${label}<input id="setting-${field.replaceAll("_", "-")}" value="${escapeHtml(settings[field])}"></label>`).join("")}
        </div>
      </div>
      <div class="settings-section">
        <h2>Text generation defaults</h2>
        <div class="field-grid three">
          <label>Provider
            <select id="setting-text-provider">
              ${["mock", "local_http", "remote_http", "openai"].map((value) => `<option value="${value}" ${settings.text_provider === value ? "selected" : ""}>${value}</option>`).join("")}
            </select>
          </label>
          <label>Model<input id="setting-text-model" value="${escapeHtml(settings.text_model)}"></label>
          <label>Timeout (seconds)<input id="setting-text-timeout-sec" type="number" min="1" max="3600" value="${settings.text_timeout_sec}"></label>
          <label class="full-span">Endpoint<input id="setting-text-endpoint" value="${escapeHtml(settings.text_endpoint)}"></label>
          <label class="full-span"><input id="setting-text-remote-consent" type="checkbox" ${privacy.remote_consent_recorded ? "checked" : ""} ${privacy.remote_consent_required ? "" : "disabled"}> I understand that prompts and source context will be sent to remote host <strong id="setting-remote-host-preview">${escapeHtml(privacy.hostname || "shown in Endpoint")}</strong>.</label>
          <label>Retry count<input id="setting-retry-count" type="number" min="0" max="10" value="${settings.retry_count}"></label>
          <label>Default language<input id="setting-default-language" value="${escapeHtml(settings.default_language)}"></label>
          <label>Default channel style<input id="setting-default-channel-style" value="${escapeHtml(settings.default_channel_style)}"></label>
          <label>Default duration (minutes)<input id="setting-default-duration" type="number" min="1" max="360" value="${Math.round(settings.default_target_duration_sec / 60)}"></label>
          <label>Text API key (${secrets.text_api_key ? "configured" : "not configured"})<input id="setting-text-api-key" type="password" autocomplete="new-password" placeholder="Leave blank to keep current value"></label>
          ${secrets.text_api_key ? '<label><input id="setting-clear-text-api-key" type="checkbox"> Delete stored text key</label>' : ""}
        </div>
      </div>
      <div class="settings-section">
        <h2>Local tools and media limits</h2>
        <div class="field-grid three">
          <label>Application port<input id="setting-application-port" type="number" min="1024" max="65535" value="${settings.application_port}"></label>
          <label>FFmpeg path<input id="setting-ffmpeg-path" value="${escapeHtml(settings.ffmpeg_path)}"></label>
          <label>Asset size limit (MB)<input id="setting-max-asset-size" type="number" min="1" max="2048" value="${settings.max_asset_size_mb}"></label>
          <label>TTS provider<select id="setting-tts-provider">${["not_configured", "mock", "manual", "elevenlabs"].map((value) => `<option value="${value}" ${settings.tts_provider === value ? "selected" : ""}>${value}</option>`).join("")}</select></label>
          <label>TTS model<input id="setting-tts-model" value="${escapeHtml(settings.tts_model)}"></label>
          <label>TTS voice<input id="setting-tts-voice" value="${escapeHtml(settings.tts_voice)}"></label>
          <label>TTS endpoint<input id="setting-tts-endpoint" value="${escapeHtml(settings.tts_endpoint)}"></label>
          <label>TTS timeout (seconds)<input id="setting-tts-timeout-sec" type="number" min="1" max="3600" value="${settings.tts_timeout_sec}"></label>
          <label>TTS API key (${secrets.tts_api_key ? "configured" : "not configured"})<input id="setting-tts-api-key" type="password" autocomplete="new-password" placeholder="Leave blank to keep current value"></label>
          ${secrets.tts_api_key ? '<label><input id="setting-clear-tts-api-key" type="checkbox"> Delete stored TTS key</label>' : ""}
        </div>
      </div>
      <div class="settings-section">
        <h2>Provider qualification</h2>
        <p>Real provider checks never run automatically. A configured provider remains NOT TESTED until an explicitly authorized, cost-capped canary has current saved evidence.</p>
        <div class="check-list">
          ${(qualification?.providers || []).map((provider) => `
            <div class="check-item">
              <strong>${escapeHtml(provider.kind)} / ${escapeHtml(provider.provider)}</strong>
              <span>${provider.configured ? "Configured" : "Not configured"}</span>
              ${badge(provider.state)}
            </div>`).join("") || '<div class="empty-state">Qualification state unavailable.</div>'}
        </div>
      </div>
      <div class="settings-section">
        <h2>Pricing provenance</h2>
        <p>Catalog ${escapeHtml(pricing.catalog_version || "unavailable")}. Estimates are separate from actual provider usage.</p>
        <div class="check-list">
          ${[pricing.text, pricing.tts].filter(Boolean).map((estimate) => `
            <div class="check-item">
              <strong>${escapeHtml(estimate.provider)} / ${escapeHtml(estimate.model)}</strong>
              <span>${estimate.status === "CURRENT" ? "Current verified catalog entry" : escapeHtml(estimate.reason || "Price unknown")}</span>
              ${badge(estimate.status)}
            </div>`).join("") || '<div class="empty-state">No priced remote provider is selected.</div>'}
        </div>
        ${(pricing.text?.acknowledgement_required || pricing.tts?.acknowledgement_required) ? '<div class="warning-banner">A selected provider price is UNKNOWN or EXPIRED. Do not rely on a cost estimate until the catalog is refreshed and acknowledged.</div>' : ""}
      </div>
      ${secretStore.portable_fallback_warning ? '<div class="warning-banner"><strong>Portable secret fallback is not encrypted.</strong> Continue only on a trusted single-user system. <label><input id="setting-portable-secret-consent" type="checkbox"> I accept this portable-storage risk.</label></div>' : `<div class="info-banner">Provider secrets are protected by ${escapeHtml(secretStore.backend || "the platform secret store")}. API responses expose metadata only.</div>`}
    </section>`;
}

export function renderBackups(backups, projects, selected = null) {
  return `
    <section class="view wide">
      ${viewHeader("Backups", "Checksum-verified local project archives", `
        <button type="button" data-action="create-all-backup">Backup all</button>
      `)}
      <div class="settings-section field-grid three">
        <label>Project
          <select id="backup-topic-id">
            ${projects.filter((project) => !project.error).map((project) => `<option value="${escapeHtml(project.topic_id)}">${escapeHtml(project.title)} / ${escapeHtml(project.topic_id)}</option>`).join("")}
          </select>
        </label>
        <label><input id="backup-include-exports" type="checkbox"> Include exports</label>
        <div><button class="primary" type="button" data-action="create-project-backup" ${projects.length ? "" : "disabled"}>Backup project</button></div>
      </div>
      <div class="backup-list">
        ${backups.length ? backups.map((backup) => `
          <article class="backup-item">
            <div class="status-row"><strong>${escapeHtml(backup.backup_id)}</strong>${badge(backup.valid === false ? "CORRUPT" : "VERIFIED")}</div>
            <p>${backup.valid === false
              ? escapeHtml(backup.error)
              : `${escapeHtml(backup.backup_type)} / ${backup.project_count || backup.projects?.length || 0} project(s) / ${escapeHtml(backup.file_count)} files`}</p>
            ${backup.valid === false ? "" : `<button type="button" data-action="inspect-backup" data-backup-id="${escapeHtml(backup.backup_id)}">Inspect</button>`}
          </article>`).join("") : '<div class="panel empty-state">No backups yet.</div>'}
      </div>
      ${selected ? `
        <div class="settings-section">
          <h2>Verified backup</h2>
          <p><strong>${escapeHtml(selected.backup_id)}</strong> / ${selected.file_count} files / checksums verified</p>
          <label>Source project
            <select id="restore-source-topic">
              ${selected.projects.map((project) => `<option value="${escapeHtml(project.topic_id)}">${escapeHtml(project.topic_id)}</option>`).join("")}
            </select>
          </label>
          <label>Restore as topic ID
            <input id="restore-target-topic" placeholder="Use a new ID when a project already exists">
          </label>
          <button class="primary" type="button" data-action="restore-backup" data-backup-id="${escapeHtml(selected.backup_id)}">Restore verified backup</button>
        </div>` : ""}
    </section>`;
}

export function renderFailure(message, retryAction = "refresh") {
  return `
    <section class="view">
      <div class="error-banner">${escapeHtml(message)}</div>
      <button type="button" data-action="${escapeHtml(retryAction)}">Retry</button>
    </section>`;
}

export function renderLoading() {
  return '<div class="loading-state">Loading...</div>';
}

function renderArtifactVersions(revisions, summary, kind, artifactId) {
  return `
    <div class="panel">
      <div class="panel-heading">
        <h2>Versions</h2>
        <button type="button" data-action="load-inline-history" data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}">Refresh</button>
      </div>
      <div class="revision-list" style="margin-top: 12px">
        ${revisions.length ? revisions.slice().reverse().map((revision) => `
          <div class="revision-item">
            <div class="status-row">
              ${badge(revision.status)}
              ${badge(revision.source)}
            </div>
            <strong class="mono">${escapeHtml(revision.revision_id)}</strong>
            <span class="timestamp">${formatDate(revision.created_at)}</span>
            <div class="inline-actions">
              <button type="button" data-action="view-inline-revision"
                      data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}"
                      data-revision-id="${escapeHtml(revision.revision_id)}">View</button>
              <button type="button" data-action="restore-inline-revision"
                      data-kind="${kind}" data-artifact-id="${escapeHtml(artifactId)}"
                      data-revision-id="${escapeHtml(revision.revision_id)}"
                      data-current-sha="${escapeHtml(summary.content_sha256 || "")}">Restore</button>
            </div>
          </div>`).join("") : '<div class="muted">Load revision history</div>'}
      </div>
    </div>`;
}

function staleBanner(summary) {
  if (!summary?.draft_stale && !summary?.approval_stale) return "";
  const reason = summary.draft_stale_reason || summary.approval_stale_reason || "Upstream revision changed";
  return `<div class="warning-banner">Downstream state is stale: ${escapeHtml(reason)}</div>`;
}

function revisionOptions(revisions, selected) {
  return revisions
    .map((revision) => `
      <option value="${escapeHtml(revision.revision_id)}" ${revision.revision_id === selected ? "selected" : ""}>
        ${escapeHtml(revision.source)} / ${formatDate(revision.created_at)}
      </option>`)
    .join("");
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
