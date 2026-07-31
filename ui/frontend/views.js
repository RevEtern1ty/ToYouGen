import { NAV_ITEMS, artifactStatus, countText, navStatus, statusClass } from "./state.js";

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
    return '<div class="empty-state">No projects</div>';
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
          <span>${escapeHtml(project.topic_id)} / ${escapeHtml(project.current_stage)}</span>
        </button>`,
    )
    .join("");
}

export function renderNavigation(view, workspace, jobs) {
  if (!workspace) return "";
  return `
    <div class="nav-heading">${escapeHtml(workspace.topic_id)}</div>
    ${NAV_ITEMS.map(([key, label]) => {
      const status = navStatus(key, workspace, jobs);
      return `
        <button class="nav-item ${view === key ? "active" : ""}"
                type="button"
                data-action="navigate"
                data-view="${key}">
          <span>${label}</span>
          <span class="nav-dot ${statusClass(status)}" title="${escapeHtml(status)}"></span>
        </button>`;
    }).join("")}`;
}

export function renderProjects(projects) {
  return `
    <section class="view">
      ${viewHeader("Projects", `${projects.length} local project${projects.length === 1 ? "" : "s"}`, `
        <button class="primary" type="button" data-action="create-project">Create project</button>
      `)}
      ${projects.length ? `
        <div class="project-grid">
          ${projects.map(renderProjectCard).join("")}
        </div>` : `
        <div class="panel empty-state">
          <button class="primary" type="button" data-action="create-project">Create first project</button>
        </div>`}
    </section>`;
}

function renderProjectCard(project) {
  const lastJob = project.last_job;
  return `
    <article class="project-card">
      <div>
        <h2>${escapeHtml(project.title)}</h2>
        <div class="topic-id">${escapeHtml(project.topic_id)}</div>
      </div>
      <div class="badge-row">
        ${badge(project.status)}
        ${badge(project.current_stage)}
        ${project.draft_count ? badge(`${project.draft_count} drafts`, "draft") : ""}
        ${project.stale_count ? badge(`${project.stale_count} stale`, "stale") : ""}
        ${badge(project.validation_state)}
      </div>
      <div class="timestamp">
        Modified ${formatDate(project.last_modified)}
        ${lastJob ? ` / ${escapeHtml(lastJob.operation)}: ${escapeHtml(lastJob.status)}` : ""}
      </div>
      ${project.error ? `<div class="error-banner">${escapeHtml(project.error)}</div>` : ""}
      <div class="inline-actions">
        <button class="primary" type="button" data-action="open-project"
                data-topic-id="${escapeHtml(project.topic_id)}"
                ${project.error ? "disabled" : ""}>Open</button>
        <button class="danger" type="button" data-action="delete-project" data-topic-id="${escapeHtml(project.topic_id)}">Delete</button>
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
        <button class="icon-button compact" type="button" data-action="remove-outline-section" data-index="${index}" title="Remove section">&times;</button>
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
          <button class="icon-button compact" type="button" data-action="move-scene-up" title="Move up" ${index <= 0 ? "disabled" : ""}>&uarr;</button>
          <button class="icon-button compact" type="button" data-action="move-scene-down" title="Move down" ${index >= scenes.length - 1 ? "disabled" : ""}>&darr;</button>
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
            <button class="icon-button compact" type="button" data-action="search-final" title="Find next">&#8595;</button>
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
  const final = workspace.final_script.summary;
  return `
    <section class="view">
      ${viewHeader("Quality", "Revision-bound checks", `
        <button type="button" data-action="validate-final" ${final.approved_revision_id ? "" : "disabled"}>Validate</button>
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
      <button class="icon-button compact" type="button" data-action="delete-asset" data-asset-id="${escapeHtml(asset.asset_id)}" title="Delete asset">&times;</button>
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
  return `
    <section class="view">
      ${viewHeader("Provider Settings", "Effective text-generation configuration")}
      <div class="metrics">
        ${metric("Language", settings.language)}
        ${metric("Style", settings.style)}
        ${metric("Duration", `${Math.round(settings.target_duration_sec / 60)} min`)}
        ${metric("Provider", settings.provider)}
        ${metric("Model", settings.model)}
        ${metric("Timeout", `${settings.timeout_sec}s`)}
        ${metric("Temperature", settings.temperature)}
      </div>
      <div class="table-wrap" style="margin-top: 14px">
        <table>
          <tbody>
            <tr><th>Scene mode</th><td>${escapeHtml(settings.scene_mode)}</td></tr>
            <tr><th>Fixed scene count</th><td>${escapeHtml(settings.fixed_scene_count ?? "Automatic")}</td></tr>
            <tr><th>Maximum scenes</th><td>${escapeHtml(settings.max_scenes)}</td></tr>
            <tr><th>Tone</th><td>${escapeHtml(settings.tone)}</td></tr>
            <tr><th>Mock provider</th><td>${settings.mock_available ? "Available" : "Unavailable"}</td></tr>
            <tr><th>Secrets</th><td>${settings.secrets_exposed ? "Visible" : "Hidden"}</td></tr>
          </tbody>
        </table>
      </div>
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
  return value ? String(value).slice(0, 10) : "-";
}

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? String(value)
    : new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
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
