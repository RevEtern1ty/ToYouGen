// Manage knowledge, product designs and listing drafts in Repurpose Studio.
import { request, topicPath } from "./api.js";
import { getLocale, t } from "./i18n.js";


const TUTORIAL_KEY = "toyougen.repurposeGuide.v1";
const KNOWLEDGE_TYPES = ["fact", "event", "person", "place", "concept", "question", "cause_effect", "comparison", "statistic", "definition", "relationship", "period", "claim", "visual_candidate", "learning_objective"];
const model = {
  topicId: null,
  tab: "overview",
  editorTab: "content",
  overview: null,
  recipes: null,
  knowledge: null,
  selected: null,
  preview: null,
  health: null,
  activeVariantId: "default",
  tutorialStep: null,
  knowledgeFilters: { query: "", itemType: "", reviewState: "", offset: 0 },
  knowledgePageSize: 50,
};


export async function loadRepurposeStudio(topicId, { force = false } = {}) {
  if (model.topicId !== topicId) {
    model.topicId = topicId;
    model.tab = "overview";
    model.editorTab = "content";
    model.overview = null;
    model.recipes = null;
    model.knowledge = null;
    model.selected = null;
    model.preview = null;
    model.health = null;
    model.activeVariantId = "default";
    model.knowledgeFilters = { query: "", itemType: "", reviewState: "", offset: 0 };
    model.tutorialStep = resumableTutorialStep();
    force = true;
  }
  if (force || !model.overview || !model.recipes) {
    [model.overview, model.recipes] = await Promise.all([
      request(topicPath(topicId, "/repurpose")),
      request(topicPath(topicId, "/repurpose/recipes")),
    ]);
  }
  if (model.overview.knowledge && (force || !model.knowledge)) {
    await loadKnowledgePage();
  }
  if (model.selected?.record?.product_id && force) {
    model.selected = await request(productPath(model.selected.record.product_id));
  }
  return model;
}


export function renderRepurposeStudio() {
  if (!model.overview || !model.recipes) return `<div class="loading-state">${h(t("common.loading"))}</div>`;
  const tabs = ["overview", "knowledge", "products", "collections", "help"];
  return `
    <section class="view repurpose-studio" data-repurpose-root>
      <header class="view-header repurpose-hero">
        <div><span class="eyebrow">${h(t("repurpose.eyebrow"))}</span>
          <h1>${h(t("repurpose.title"))}</h1>
          <p>${h(t("repurpose.subtitle"))}</p>
        </div>
        <div class="inline-actions">
          <span class="status-badge ready">${h(t("repurpose.local_first"))}</span>
          <button type="button" data-action="repurpose-tutorial-start">${h(t("repurpose.tutorial.start"))}</button>
          <button class="primary" type="button" data-action="repurpose-analyze">${h(t("repurpose.analyze"))}</button>
        </div>
      </header>
      <nav class="repurpose-tabs" aria-label="${h(t("repurpose.title"))}">
        ${tabs.map((tab) => `<button type="button" class="${model.tab === tab ? "active" : ""}" data-action="repurpose-tab" data-tab="${tab}" aria-selected="${model.tab === tab}">${h(t(`repurpose.tab.${tab}`))}</button>`).join("")}
      </nav>
      ${model.tutorialStep !== null ? tutorialPanel() : ""}
      ${model.tab === "overview" ? overviewPanel() : ""}
      ${model.tab === "knowledge" ? knowledgePanel() : ""}
      ${model.tab === "products" ? productsPanel() : ""}
      ${model.tab === "collections" ? collectionsPanel() : ""}
      ${model.tab === "help" ? helpPanel() : ""}
    </section>`;
}


export async function handleRepurposeAction(
  action,
  button,
  {
    render,
    toast,
    guard = () => true,
    markClean = () => {},
    markDirty = () => {},
  },
) {
  if (!action.startsWith("repurpose-")) return false;
  const topic = model.topicId;
  const discardActions = new Set([
    "repurpose-tab",
    "repurpose-close-product",
    "repurpose-editor-tab",
    "repurpose-analyze",
    "repurpose-create-product",
    "repurpose-select-product",
    "repurpose-select-revision",
    "repurpose-duplicate-product",
    "repurpose-preview-product",
    "repurpose-validate-product",
    "repurpose-approve-product",
    "repurpose-render-product",
    "repurpose-export-product",
    "repurpose-select-variant",
  ]);
  const discardsDirtyForm = discardActions.has(action);
  if (discardsDirtyForm) {
    if (!guard()) return true;
  }
  if (action === "repurpose-tab") {
    model.tab = button.dataset.tab;
    if (model.tab === "knowledge" && model.overview.knowledge && !model.knowledge) {
      await loadKnowledgePage();
    }
  } else if (action === "repurpose-close-product") {
    model.selected = null;
    model.preview = null;
    model.editorTab = "content";
    model.activeVariantId = "default";
    model.health = null;
  } else if (action === "repurpose-editor-tab") {
    model.editorTab = button.dataset.tab;
  } else if (action === "repurpose-analyze") {
    const payload = await post(topicPath(topic, "/repurpose/analyze"), {});
    model.knowledge = { ...payload.result, catalog_revision_id: payload.result.revision_id };
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.analyzed"), "success");
  } else if (action === "repurpose-create-product") {
    const collectionId = document.querySelector("#repurpose-create-collection")?.value || null;
    model.selected = await post(topicPath(topic, "/repurpose/products"), {
      recipe_id: button.dataset.recipeId,
      collection_id: collectionId,
    });
    model.tab = "products";
    model.editorTab = "content";
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.created"), "success");
  } else if (action === "repurpose-select-product") {
    model.selected = await request(productPath(button.dataset.productId));
    model.tab = "products";
    model.editorTab = "content";
    model.preview = null;
    model.activeVariantId = "default";
    model.health = null;
  } else if (action === "repurpose-select-revision") {
    model.selected = await request(`${productPath(button.dataset.productId)}?revision_id=${encodeURIComponent(button.dataset.revisionId)}`);
    model.preview = null;
    model.activeVariantId = "default";
    model.health = null;
  } else if (action === "repurpose-save-product") {
    model.selected = await saveProduct();
    await loadRepurposeStudio(topic, { force: true });
    markClean();
    toast(t("repurpose.toast.saved"), "success");
  } else if (action === "repurpose-duplicate-product") {
    model.selected = await post(`${productPath(currentProductId())}/duplicate`, {});
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.duplicated"), "success");
  } else if (action === "repurpose-preview-product") {
    const variant = activeVariant();
    const payload = await post(`${productPath(currentProductId())}/preview`, {
      revision_id: currentRevisionId(),
      profile: variant ? (variant.page_size === "US_LETTER" ? "US_LETTER_PDF" : "A4_PDF") : (document.querySelector("#repurpose-preview-profile")?.value || "A4_PDF"),
      page: 1,
      variant_id: variant?.variant_id || null,
    });
    model.preview = payload.result;
    model.editorTab = "preview";
  } else if (action === "repurpose-preview-page") {
    const page = Math.max(
      1,
      Number(model.preview?.page || 1) + Number(button.dataset.direction || 0),
    );
    const payload = await post(`${productPath(currentProductId())}/preview`, {
      revision_id: currentRevisionId(),
      profile: model.preview?.profile || "A4_PDF",
      page,
      variant_id: model.preview?.variant_id === "default" ? null : model.preview?.variant_id,
    });
    model.preview = payload.result;
  } else if (action === "repurpose-validate-product") {
    const payload = await post(`${productPath(currentProductId())}/validate`, {
      revision_id: currentRevisionId(),
    });
    model.selected = await request(productPath(currentProductId()));
    model.editorTab = "publish";
    toast(payload.result.valid ? t("repurpose.toast.valid") : t("repurpose.toast.blocked"), payload.result.valid ? "success" : "warning");
  } else if (action === "repurpose-approve-product") {
    model.selected = await post(`${productPath(currentProductId())}/approve`, {
      expected_revision_id: currentRevisionId(),
    });
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.approved"), "success");
  } else if (action === "repurpose-render-product") {
    await post(`${productPath(currentProductId())}/render`, {
      revision_id: currentRevisionId(),
      variant_id: activeVariant()?.variant_id || null,
    });
    toast(t("repurpose.toast.rendered"), "success");
  } else if (action === "repurpose-export-product") {
    await post(`${productPath(currentProductId())}/export`, {
      expected_revision_id: currentRevisionId(),
      variant_id: activeVariant()?.variant_id || null,
    });
    model.selected = await request(productPath(currentProductId()));
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.exported"), "success");
  } else if (action === "repurpose-product-health") {
    model.health = await post(`${productPath(currentProductId())}/health`, {
      revision_id: currentRevisionId(),
      mode: document.querySelector("#repurpose-quality-mode")?.value || "production",
      render_outputs: true,
    });
    model.editorTab = "publish";
  } else if (action === "repurpose-auto-compose") {
    const payload = variantFormPayload();
    const variant = await post(`${productPath(currentProductId())}/variants`, payload);
    model.activeVariantId = variant.variant_id;
    model.preview = null;
    await loadRepurposeStudio(topic, { force: true });
    markClean();
    toast(t("repurpose.toast.variant"), "success");
  } else if (action === "repurpose-select-variant") {
    model.activeVariantId = button.dataset.variantId || "default";
    model.preview = null;
  } else if (action === "repurpose-create-product-line") {
    await createProductLine();
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.product_line"), "success");
  } else if (action === "repurpose-review-knowledge") {
    await post(topicPath(topic, `/repurpose/knowledge/${encodeURIComponent(button.dataset.knowledgeId)}/review`), {
      expected_catalog_revision_id: model.knowledge.catalog_revision_id,
      decision: button.dataset.decision,
    });
    await loadRepurposeStudio(topic, { force: true });
  } else if (action === "repurpose-add-knowledge") {
    await addKnowledge();
    await loadRepurposeStudio(topic, { force: true });
  } else if (action === "repurpose-knowledge-filter") {
    model.knowledgeFilters = {
      query: document.querySelector("#repurpose-knowledge-query")?.value.trim() || "",
      itemType: document.querySelector("#repurpose-knowledge-type")?.value || "",
      reviewState: document.querySelector("#repurpose-knowledge-review")?.value || "",
      offset: 0,
    };
    await loadKnowledgePage();
  } else if (action === "repurpose-knowledge-page") {
    const direction = Number(button.dataset.direction || 0);
    model.knowledgeFilters.offset = Math.max(
      0,
      model.knowledgeFilters.offset + direction * model.knowledgePageSize,
    );
    await loadKnowledgePage();
  } else if (action === "repurpose-create-collection") {
    await createCollection();
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.collection"), "success");
  } else if (action === "repurpose-create-bundle") {
    await createBundle();
    await loadRepurposeStudio(topic, { force: true });
    model.tab = "products";
    toast(t("repurpose.toast.bundle"), "success");
  } else if (action === "repurpose-design-template") {
    const select = document.querySelector("#repurpose-design-template");
    if (select) select.value = button.dataset.templateId;
    document.querySelectorAll(".repurpose-design-preset").forEach((node) => {
      node.classList.toggle("active", node.dataset.templateId === button.dataset.templateId);
    });
    markDirty();
    return true;
  } else if (action === "repurpose-open-issue") {
    model.editorTab = button.dataset.tab || "publish";
  } else if (action === "repurpose-restore-slot") {
    const slot = button.closest(".repurpose-slot");
    const body = slot?.querySelector(".slot-body");
    if (body) body.value = slot.dataset.originalBody || "";
    markDirty();
    return true;
  } else if (action === "repurpose-move-slot") {
    moveSlot(button.closest(".repurpose-slot"), Number(button.dataset.direction));
    markDirty();
    return true;
  } else if (action === "repurpose-tutorial-start") {
    model.tutorialStep = 0;
    writeTutorial({ step: 0, completed: false });
  } else if (action === "repurpose-tutorial-next") {
    const next = model.tutorialStep + 1;
    if (next >= 8) {
      model.tutorialStep = null;
      writeTutorial({ step: 7, completed: true });
    } else {
      model.tutorialStep = next;
      writeTutorial({ step: next, completed: false });
    }
  } else if (action === "repurpose-tutorial-close") {
    model.tutorialStep = null;
  } else {
    return false;
  }
  await render();
  if (model.tutorialStep !== null) {
    document.querySelector(
      ".repurpose-tutorial [data-action='repurpose-tutorial-close']",
    )?.focus();
  } else if (action === "repurpose-tutorial-close") {
    document.querySelector(
      "[data-action='repurpose-tutorial-start']",
    )?.focus();
  }
  if (discardsDirtyForm) markClean();
  return true;
}


function overviewPanel() {
  const knowledge = model.overview.knowledge;
  const recommendations = model.overview.recommendations || [];
  return `<div class="repurpose-panel-stack">
    ${knowledge ? `
      <section class="metric-grid repurpose-metrics">
        ${metric("repurpose.metric.facts", knowledge.verified_facts)}
        ${metric("repurpose.metric.events", knowledge.dated_events)}
        ${metric("repurpose.metric.questions", knowledge.questions)}
        ${metric("repurpose.metric.visuals", knowledge.reusable_visuals)}
      </section>
      ${knowledge.stale ? banner("warning", "repurpose.stale.knowledge") : ""}` : `
      <section class="empty-state"><h2>${h(t("repurpose.empty.knowledge.title"))}</h2><p>${h(t("repurpose.empty.knowledge.body"))}</p><button class="primary" type="button" data-action="repurpose-analyze">${h(t("repurpose.analyze"))}</button></section>`}
    <section class="panel"><div class="section-heading"><div><h2>${h(t("repurpose.recommendations.title"))}</h2><p>${h(t("repurpose.recommendations.body"))}</p></div></div>
      ${creationCollectionPicker()}
      <div class="repurpose-recipe-grid">${recommendations.map(recommendationCard).join("") || `<p>${h(t("repurpose.empty.recommendations"))}</p>`}</div>
    </section>
    <section class="info-banner"><strong>${h(t("repurpose.marketplace.title"))}</strong> ${h(t("repurpose.marketplace.offline"))}</section>
  </div>`;
}


function recommendationCard(item) {
  return `<article class="repurpose-recipe-card fit-${h(item.fit)}">
    <div><span class="status-badge ${h(item.status || item.fit)}">${h(t(`repurpose.opportunity.${item.status || item.fit}`))}</span><span class="opportunity-score">${Number(item.score || 0)}/100</span><span class="eyebrow">${h(t(`repurpose.family.${item.family}`))}</span></div>
    <h3>${h(recipeName(item))}</h3><p>${h(recipeDescription(item))}</p>
    <ul>${(item.reason_details || []).map((reason) => `<li>${h(reasonText(reason))}</li>`).join("")}</ul>
    ${(item.missing_inputs || []).length ? `<details><summary>${h(t("repurpose.opportunity.missing"))}</summary><ul>${item.missing_inputs.map((value) => `<li>${h(value.code)} · ${Number(value.count || 0)}</li>`).join("")}</ul></details>` : ""}
    <button class="primary" type="button" data-action="repurpose-create-product" data-recipe-id="${h(item.recipe_id)}" ${item.status === "blocked" || item.fit === "unavailable" ? "disabled" : ""}>${h(t("repurpose.create_from_recipe"))}</button>
  </article>`;
}


function knowledgePanel() {
  if (!model.knowledge) return `<section class="empty-state"><h2>${h(t("repurpose.empty.knowledge.title"))}</h2><button class="primary" type="button" data-action="repurpose-analyze">${h(t("repurpose.analyze"))}</button></section>`;
  const items = model.knowledge.items || [];
  const start = model.knowledge.total ? model.knowledge.offset + 1 : 0;
  const end = Math.min(model.knowledge.total, model.knowledge.offset + items.length);
  return `<div class="repurpose-panel-stack">
    <section class="panel"><div class="section-heading"><div><h2>${h(t("repurpose.knowledge.title"))}</h2><p>${h(t("repurpose.knowledge.provenance"))}</p></div><details><summary>${h(t("repurpose.technical_details"))}</summary><code>${h(model.knowledge.catalog_revision_id)}</code></details></div>
      <div class="field-grid three repurpose-knowledge-filters"><label>${h(t("repurpose.knowledge.search"))}<input id="repurpose-knowledge-query" value="${h(model.knowledgeFilters.query)}"></label><label>${h(t("repurpose.knowledge.filter_type"))}<select id="repurpose-knowledge-type"><option value="">${h(t("repurpose.filter.all"))}</option>${KNOWLEDGE_TYPES.map((value) => `<option value="${value}" ${model.knowledgeFilters.itemType === value ? "selected" : ""}>${h(t(`repurpose.knowledge_type.${value}`))}</option>`).join("")}</select></label><label>${h(t("repurpose.knowledge.filter_review"))}<select id="repurpose-knowledge-review"><option value="">${h(t("repurpose.filter.all"))}</option>${["approved", "needs_review", "rejected"].map((value) => `<option value="${value}" ${model.knowledgeFilters.reviewState === value ? "selected" : ""}>${h(t(`repurpose.review_state.${value}`))}</option>`).join("")}</select></label></div><div class="inline-actions"><button type="button" data-action="repurpose-knowledge-filter">${h(t("repurpose.knowledge.apply_filters"))}</button><span>${h(t("repurpose.knowledge.range", { start, end, total: model.knowledge.total }))}</span></div>
      <div class="repurpose-knowledge-list">${items.map((item) => `<article class="repurpose-knowledge-item">
        <div><span class="status-badge ${h(item.verification_status)}">${h(t(`repurpose.verification.${item.verification_status}`))}</span><span class="eyebrow">${h(t(`repurpose.knowledge_type.${item.type}`))}</span></div>
        <h3>${h(item.title)}</h3><p>${h(item.short_body)}</p>
        ${item.near_duplicate_of ? `<div class="warning-banner">${h(t("repurpose.knowledge.near_duplicate", { score: Math.round(Number(item.near_duplicate_score || 0) * 100) }))}</div>` : ""}
        <details><summary>${h(t("repurpose.provenance"))}</summary><code>${h((item.claim_refs || []).join(", ") || item.origin_hash)}</code></details>
        ${item.approval_status === "needs_review" ? `<div class="inline-actions"><button type="button" data-action="repurpose-review-knowledge" data-knowledge-id="${h(item.knowledge_id)}" data-decision="approve">${h(t("common.approve"))}</button><button class="danger" type="button" data-action="repurpose-review-knowledge" data-knowledge-id="${h(item.knowledge_id)}" data-decision="reject">${h(t("repurpose.reject"))}</button></div>` : ""}
      </article>`).join("") || `<p>${h(t("repurpose.empty.knowledge.body"))}</p>`}</div><div class="inline-actions"><button type="button" data-action="repurpose-knowledge-page" data-direction="-1" ${model.knowledge.offset <= 0 ? "disabled" : ""}>${h(t("common.previous"))}</button><button type="button" data-action="repurpose-knowledge-page" data-direction="1" ${end >= model.knowledge.total ? "disabled" : ""}>${h(t("common.next"))}</button></div>
    </section>
    <section class="panel"><h2>${h(t("repurpose.knowledge.manual.title"))}</h2><div class="field-grid three">
      <label>${h(t("repurpose.knowledge.manual.type"))}<select id="repurpose-manual-type">${KNOWLEDGE_TYPES.map((value) => `<option value="${value}">${h(t(`repurpose.knowledge_type.${value}`))}</option>`).join("")}</select></label>
      <label>${h(t("repurpose.field.title"))}<input id="repurpose-manual-title" maxlength="160"></label>
      <label>${h(t("repurpose.field.language"))}<input id="repurpose-manual-language" value="${h(getLocale())}" maxlength="32"></label>
      <label>${h(t("repurpose.knowledge.manual.date"))}<input id="repurpose-manual-date" maxlength="80"></label><label>${h(t("repurpose.knowledge.manual.answer"))}<input id="repurpose-manual-answer" maxlength="500"></label>
    </div><label class="field-block">${h(t("repurpose.field.body"))}<textarea id="repurpose-manual-body" rows="3"></textarea></label><p class="form-help">${h(t("repurpose.knowledge.manual.type_help"))}</p><button class="primary" type="button" data-action="repurpose-add-knowledge">${h(t("repurpose.knowledge.manual.add"))}</button></section>
  </div>`;
}


function productsPanel() {
  const products = model.overview.products || [];
  if (model.selected) return productEditor(products);
  const recommendations = new Map((model.overview.recommendations || []).map((item) => [item.recipe_id, item]));
  return `<div class="repurpose-library"><aside class="panel"><h2>${h(t("repurpose.products.title"))}</h2><div class="product-list">${products.map(productButton).join("") || `<p>${h(t("repurpose.products.empty"))}</p>`}</div></aside>
    <section class="panel"><h2>${h(t("repurpose.recipes.title"))}</h2>${creationCollectionPicker()}<div class="repurpose-recipe-grid">${(model.recipes.recipes || []).filter((item) => item.family !== "bundle").map((item) => { const fit = recommendations.get(item.recipe_id); return `<article class="repurpose-recipe-card fit-${h(fit?.fit || "unavailable")}"><span class="eyebrow">${h(t(`repurpose.family.${item.family}`))}</span><h3>${h(recipeName(item))}</h3><p>${h(recipeDescription(item))}</p>${fit ? `<ul>${(fit.reason_details || []).map((reason) => `<li>${h(reasonText(reason))}</li>`).join("")}</ul>` : ""}<button type="button" data-action="repurpose-create-product" data-recipe-id="${h(item.recipe_id)}" ${fit?.status !== "blocked" && fit?.fit && fit.fit !== "unavailable" ? "" : "disabled"}>${h(t("repurpose.create_from_recipe"))}</button></article>`; }).join("")}</div></section></div>`;
}


function productButton(item) {
  return `<button class="product-library-item" type="button" data-action="repurpose-select-product" data-product-id="${h(item.record.product_id)}"><strong>${h(item.record.title)}</strong><span>${h(t(`repurpose.family.${item.record.family}`))}</span><span class="status-badge ${h(item.effective_status)}">${h(t(`repurpose.status.${item.effective_status}`))}</span></button>`;
}


function productEditor(products) {
  const product = model.selected;
  const revision = product.revision;
  const tabs = ["content", "design", "preview", "listing", "publish", "export"];
  const revisionIds = product.record.revision_ids || [];
  return `<div class="repurpose-library"><aside class="panel product-sidebar"><button type="button" data-action="repurpose-close-product">${h(t("common.back"))}</button><h2>${h(t("repurpose.products.title"))}</h2>${products.map(productButton).join("")}</aside>
    <section class="panel product-editor">
      <div class="section-heading"><div><span class="eyebrow">${h(t(`repurpose.family.${revision.family}`))} · ${h(t("repurpose.recipe_version", { version: revision.recipe_version }))}</span><h2>${h(revision.title)}</h2><details class="technical-details"><summary>${h(t("repurpose.technical_details"))}</summary><code>${h(revision.recipe_id)} · ${h(revision.revision_id)}</code></details></div><div class="inline-actions"><span class="status-badge ${h(product.effective_status)}">${h(t(`repurpose.status.${product.effective_status}`))}</span><button type="button" data-action="repurpose-duplicate-product">${h(t(product.stale ? "repurpose.rebuild_current" : "repurpose.duplicate"))}</button></div></div>
      ${healthSummary(product)}
      <details class="revision-history"><summary>${h(t("repurpose.revisions"))} (${revisionIds.length})</summary><div class="inline-actions">${revisionIds.map((revisionId, index) => `<button type="button" data-action="repurpose-select-revision" data-product-id="${h(product.record.product_id)}" data-revision-id="${h(revisionId)}" class="${revisionId === revision.revision_id ? "active" : ""}">${h(t("repurpose.revision_label", { number: index + 1 }))}</button>`).join("")}</div></details>
      ${!product.current ? banner("warning", "repurpose.historical") : ""}
      ${product.stale ? banner("warning", "repurpose.stale.product") : ""}
      <nav class="repurpose-editor-tabs">${tabs.map((tab) => `<button type="button" data-action="repurpose-editor-tab" data-tab="${tab}" class="${model.editorTab === tab ? "active" : ""}">${h(t(`repurpose.editor.${tab}`))}</button>`).join("")}</nav>
      ${model.editorTab === "content" ? contentEditor(revision, product.current) : ""}
      ${model.editorTab === "design" ? designEditor(revision, product.current) : ""}
      ${model.editorTab === "preview" ? previewEditor(revision) : ""}
      ${model.editorTab === "listing" ? listingEditor(revision, product.current) : ""}
      ${model.editorTab === "publish" ? publishPanel(product) : ""}
      ${model.editorTab === "export" ? exportPanel(product) : ""}
    </section></div>`;
}


function contentEditor(revision, editable = true) {
  if (revision.family === "bundle") return `<section class="repurpose-panel-stack"><h3>${h(t("repurpose.bundle.members"))}</h3>${revision.member_revisions.map((item) => `<code>${h(item.product_id)} @ ${h(item.revision_id)}</code>`).join("")}</section>`;
  const disabled = editable ? "" : "disabled";
  return `<div class="repurpose-panel-stack"><div class="field-grid"><label>${h(t("repurpose.field.title"))}<input id="repurpose-product-title" data-dirty="true" value="${h(revision.title)}" maxlength="160" ${disabled}></label><label>${h(t("repurpose.field.language"))}<input id="repurpose-product-language" data-dirty="true" value="${h(revision.language)}" maxlength="32" ${disabled}></label></div>
    <div id="repurpose-slots">${revision.content_slots.map((slot) => `<article class="repurpose-slot" data-slot-id="${h(slot.slot_id)}" data-original-body="${h(slot.original_body)}"><div class="slot-order"><button type="button" data-action="repurpose-move-slot" data-direction="-1" aria-label="${h(t("repurpose.move_up"))}" ${disabled}>↑</button><button type="button" data-action="repurpose-move-slot" data-direction="1" aria-label="${h(t("repurpose.move_down"))}" ${disabled}>↓</button><label><input class="slot-enabled" data-dirty="true" type="checkbox" ${slot.enabled ? "checked" : ""} ${disabled}> ${h(t("repurpose.enabled"))}</label><button type="button" data-action="repurpose-restore-slot" ${disabled}>${h(t("repurpose.restore_generated"))}</button></div><label>${h(t("repurpose.field.title"))}<input class="slot-title" data-dirty="true" value="${h(slot.title)}" ${disabled}></label><label>${h(t("repurpose.field.body"))}<textarea class="slot-body" data-dirty="true" rows="3" ${disabled}>${h(slot.body)}</textarea></label><div class="field-grid"><label>${h(t("repurpose.visual_revision"))}${visualSelect(slot.visual_revision_id, disabled)}</label><label><input class="slot-rights" data-dirty="true" type="checkbox" ${revision.rights_confirmations[slot.visual_revision_id] ? "checked" : ""} ${disabled}> ${h(t("repurpose.rights_confirm"))}</label><label><input class="slot-override" data-dirty="true" type="checkbox" ${slot.provenance.explicit_factual_override ? "checked" : ""} ${disabled}> ${h(t("repurpose.factual_override"))}</label></div>${slot.visual_revision_id ? `<figure class="repurpose-visual-choice"><img loading="lazy" decoding="async" src="${h(topicPath(model.topicId, `/visuals/revisions/${encodeURIComponent(slot.visual_revision_id)}/preview`))}" alt="${h(t("repurpose.visual.selected_alt"))}"><figcaption>${h(t("repurpose.visual.selected"))}</figcaption></figure>` : ""}<details><summary>${h(t("repurpose.provenance"))}</summary><code>${h(slot.knowledge_id)} · ${h((slot.provenance.claim_refs || []).join(", "))}</code></details></article>`).join("")}</div>
    ${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}</div>`;
}


function designEditor(revision, editable = true) {
  const design = revision.design;
  const disabled = editable ? "" : "disabled";
  return `<div class="repurpose-panel-stack"><div class="repurpose-design-presets">${model.recipes.design_templates.map((item) => `<button type="button" class="repurpose-design-preset ${item.template_id === design.template_id ? "active" : ""}" data-action="repurpose-design-template" data-template-id="${h(item.template_id)}" ${disabled}><span class="design-swatch" style="--preset-bg:${h(item.tokens.background)};--preset-accent:${h(item.tokens.accent)};--preset-border:${h(item.tokens.border)}"></span><strong>${h(templateName(item))}</strong><small>${h(translated(`repurpose.template.${item.template_id}.description`, item.display_name))}</small></button>`).join("")}</div><div class="field-grid three"><label>${h(t("repurpose.design.template"))}<select id="repurpose-design-template" data-dirty="true" ${disabled}>${model.recipes.design_templates.map((item) => `<option value="${h(item.template_id)}" ${item.template_id === design.template_id ? "selected" : ""}>${h(templateName(item))}</option>`).join("")}</select></label><label>${h(t("repurpose.design.page_size"))}<select id="repurpose-page-size" data-dirty="true" ${disabled}><option value="A4" ${design.page_size === "A4" ? "selected" : ""}>A4</option><option value="US_LETTER" ${design.page_size === "US_LETTER" ? "selected" : ""}>US Letter</option></select></label><label>${h(t("repurpose.design.text_density"))}<select id="repurpose-text-density" data-dirty="true" ${disabled}>${["airy", "comfortable", "compact"].map((item) => `<option value="${item}" ${item === design.text_density ? "selected" : ""}>${h(t(`repurpose.density.${item}`))}</option>`).join("")}</select></label><label>${h(t("repurpose.design.typography"))}<input id="repurpose-typography-scale" data-dirty="true" type="number" min="0.75" max="1.35" step="0.05" value="${design.typography_scale}" ${disabled}></label><label>${h(t("repurpose.design.footer"))}<input id="repurpose-footer" data-dirty="true" maxlength="120" value="${h(design.footer)}" ${disabled}></label><label>${h(t("repurpose.design.image_crop"))}<select id="repurpose-image-crop" data-dirty="true" ${disabled}>${["cover", "contain", "none"].map((item) => `<option value="${item}" ${item === design.image_crop ? "selected" : ""}>${h(t(`repurpose.crop.${item}`))}</option>`).join("")}</select></label></div><div class="info-banner">${h(t("repurpose.design.authoritative"))}</div>${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}${variantStudio(revision, editable)}</div>`;
}


function variantStudio(revision, editable = true) {
  if (revision.family === "bundle") return "";
  const variants = productVariants();
  const active = activeVariant();
  const count = active?.content_count || revision.content_slots.filter((item) => item.enabled).length;
  const themes = new Set(["museum_archive", "documentary", "vintage_editorial", "modern_reference", "academic_clean", "illustrated_learning"]);
  const themeOptions = (model.recipes.design_templates || []).filter((item) => themes.has(item.template_id));
  const marketplaceOptions = model.recipes.marketplace_profiles || [];
  const disabled = editable ? "" : "disabled";
  const recipeControl = revision.recipe_id === "fact_card_set"
    ? `<label>${h(t("repurpose.variant.card_mode"))}<select id="repurpose-variant-mode" data-dirty="true" ${disabled}>${["front_only", "front_back", "individual_cards"].map((item) => `<option value="${item}" ${active?.options?.card_mode === item ? "selected" : ""}>${h(t(`repurpose.variant.card_mode.${item}`))}</option>`).join("")}</select></label><label>${h(t("repurpose.variant.ordering"))}<select id="repurpose-variant-ordering" data-dirty="true" ${disabled}>${["master", "title", "chronological"].map((item) => `<option value="${item}" ${active?.options?.ordering === item ? "selected" : ""}>${h(t(`repurpose.variant.ordering.${item}`))}</option>`).join("")}</select></label>`
    : revision.recipe_id === "timeline_poster"
    ? `<label>${h(t("repurpose.variant.timeline_layout"))}<select id="repurpose-variant-mode" data-dirty="true" ${disabled}>${["vertical_timeline", "horizontal_timeline", "museum_timeline"].map((item) => `<option value="${item}" ${active?.options?.timeline_layout === item ? "selected" : ""}>${h(t(`repurpose.variant.timeline_layout.${item}`))}</option>`).join("")}</select></label>`
    : "";
  return `<section class="variant-studio panel inset"><div class="section-heading"><div><span class="eyebrow">${h(t("repurpose.variant.eyebrow"))}</span><h3>${h(t("repurpose.variant.title"))}</h3><p>${h(t("repurpose.variant.body"))}</p></div><button class="primary" type="button" data-action="repurpose-auto-compose" ${disabled}>${h(t("repurpose.variant.auto_compose"))}</button></div>
    <div class="variant-picker"><button type="button" data-action="repurpose-select-variant" data-variant-id="default" class="${model.activeVariantId === "default" ? "active" : ""}">${h(t("repurpose.variant.master"))}</button>${variants.map((item, index) => `<button type="button" data-action="repurpose-select-variant" data-variant-id="${h(item.variant_id)}" class="${model.activeVariantId === item.variant_id ? "active" : ""}">${h(t("repurpose.variant.number", { number: index + 1 }))} · ${h(item.language.toUpperCase())} · ${h(item.page_size)}</button>`).join("")}</div>
    <div class="disclosure-tier"><span>1</span><strong>${h(t("repurpose.variant.quick"))}</strong></div><div class="field-grid three"><label>${h(t("repurpose.variant.audience"))}<select id="repurpose-variant-audience" data-dirty="true" ${disabled}>${["general", "history_enthusiast", "student", "teacher", "younger_audience"].map((item) => `<option value="${item}" ${active?.audience === item ? "selected" : ""}>${h(t(`repurpose.audience.${item}`))}</option>`).join("")}</select></label><label>${h(t("repurpose.variant.theme"))}<select id="repurpose-variant-theme" data-dirty="true" ${disabled}>${themeOptions.map((item) => `<option value="${h(item.template_id)}" ${(active?.theme_id || revision.design.template_id) === item.template_id ? "selected" : ""}>${h(templateName(item))}</option>`).join("")}</select></label><label>${h(t("repurpose.variant.page_size"))}<select id="repurpose-variant-page-size" data-dirty="true" ${disabled}><option value="A4" ${(active?.page_size || revision.design.page_size) === "A4" ? "selected" : ""}>A4</option><option value="US_LETTER" ${(active?.page_size || revision.design.page_size) === "US_LETTER" ? "selected" : ""}>US Letter</option></select></label></div>
    <details class="variant-tier" open><summary><span>2</span>${h(t("repurpose.variant.customize"))}</summary><div class="field-grid three"><label>${h(t("repurpose.variant.language"))}<output>${h((active?.language || revision.language).toUpperCase())}</output><small>${h(t("repurpose.variant.language_locked"))}</small></label><label>${h(t("repurpose.variant.content_count"))}<input id="repurpose-variant-count" data-dirty="true" type="number" min="4" max="48" value="${count}" ${disabled}></label><label>${h(t("repurpose.variant.density"))}<select id="repurpose-variant-density" data-dirty="true" ${disabled}>${["airy", "comfortable", "compact"].map((item) => `<option value="${item}" ${(active?.density || revision.design.text_density) === item ? "selected" : ""}>${h(t(`repurpose.density.${item}`))}</option>`).join("")}</select></label>${recipeControl}</div></details>
    <details class="variant-tier"><summary><span>3</span>${h(t("repurpose.variant.advanced"))}</summary><div class="field-grid"><label>${h(t("repurpose.variant.marketplace"))}<select id="repurpose-variant-marketplace" data-dirty="true" ${disabled}>${marketplaceOptions.map((item) => `<option value="${h(item.profile_version)}" ${(active?.marketplace_profile || "etsy-local-v1") === item.profile_version ? "selected" : ""}>${h(item.label)}</option>`).join("")}</select></label></div><p class="form-help">${h(t("repurpose.variant.advanced_help"))}</p></details>
  </section>`;
}


function previewEditor() {
  const preferred = model.selected?.revision?.design?.page_size === "US_LETTER" ? "US_LETTER_PDF" : "A4_PDF";
  const selected = model.preview?.profile || preferred;
  return `<div class="repurpose-preview-layout"><div class="preview-toolbar"><label>${h(t("repurpose.preview.format"))}<select id="repurpose-preview-profile"><option value="A4_PDF" ${selected === "A4_PDF" ? "selected" : ""}>${h(t("repurpose.format.a4_pdf"))}</option><option value="US_LETTER_PDF" ${selected === "US_LETTER_PDF" ? "selected" : ""}>${h(t("repurpose.format.us_letter_pdf"))}</option></select></label><button class="primary" type="button" data-action="repurpose-preview-product">${h(t("repurpose.preview.generate"))}</button></div>${model.preview ? `<div class="preview-page-nav"><button type="button" data-action="repurpose-preview-page" data-direction="-1" ${model.preview.page <= 1 ? "disabled" : ""}>${h(t("common.previous"))}</button><strong>${h(t("repurpose.preview.page", { page: model.preview.page, total: model.preview.page_count }))}</strong><button type="button" data-action="repurpose-preview-page" data-direction="1" ${model.preview.page >= model.preview.page_count ? "disabled" : ""}>${h(t("common.next"))}</button></div><figure class="repurpose-preview"><img src="${h(model.preview.content_url)}" alt="${h(t("repurpose.preview.alt"))}"><figcaption>${h(formatProfile(model.preview.profile))} · ${model.preview.width}×${model.preview.height}${model.preview.overflow ? ` · ${h(t("repurpose.preview.overflow"))}` : ""}</figcaption></figure>` : `<div class="empty-state">${h(t("repurpose.preview.empty"))}</div>`}</div>`;
}


function listingEditor(revision, editable = true) {
  const listing = revision.listing;
  const disabled = editable ? "" : "disabled";
  return `<div class="repurpose-panel-stack"><div class="info-banner">${h(t("repurpose.marketplace.offline"))}</div><label class="field-block">${h(t("repurpose.listing.title"))}<input id="repurpose-listing-title" data-dirty="true" maxlength="140" value="${h(listing.title)}" ${disabled}><small id="repurpose-listing-title-count">${listing.title.length}/140</small></label><label class="field-block">${h(t("repurpose.listing.summary"))}<input id="repurpose-listing-summary" data-dirty="true" maxlength="240" value="${h(listing.short_summary)}" ${disabled}><small id="repurpose-listing-summary-count">${listing.short_summary.length}/240</small></label><label class="field-block">${h(t("repurpose.listing.description"))}<textarea id="repurpose-listing-description" data-dirty="true" rows="8" ${disabled}>${h(listing.description)}</textarea></label><label class="field-block">${h(t("repurpose.listing.tags"))}<input id="repurpose-listing-tags" data-dirty="true" value="${h(listing.tags.join(", "))}" ${disabled}><small id="repurpose-listing-tags-count">${h(t("repurpose.listing.tag_count", { count: listing.tags.length, max: 13 }))}</small></label><label class="field-block">${h(t("repurpose.listing.contents"))}<textarea id="repurpose-listing-contents" data-dirty="true" rows="4" ${disabled}>${h(listing.contents.join("\n"))}</textarea></label><label class="field-block">${h(t("repurpose.listing.printing"))}<textarea id="repurpose-listing-printing" data-dirty="true" rows="3" ${disabled}>${h(listing.printing_instructions)}</textarea></label><label class="field-block">${h(t("repurpose.listing.usage"))}<textarea id="repurpose-listing-usage" data-dirty="true" rows="3" ${disabled}>${h(listing.usage_notes)}</textarea></label><label class="field-block">${h(t("repurpose.listing.disclosure"))}<textarea id="repurpose-listing-disclosure" data-dirty="true" rows="2" ${disabled}>${h(listing.ai_disclosure)}</textarea></label>${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}${listingStudioPanel()}</div>`;
}


function listingStudioPanel() {
  const latest = model.selected?.exports?.[0];
  const mockups = latest?.listing_mockups?.mockups || [];
  const buyer = latest?.buyer_experience;
  return `<section class="panel inset"><span class="eyebrow">${h(t("repurpose.listing_studio.eyebrow"))}</span><h3>${h(t("repurpose.listing_studio.title"))}</h3><p>${h(t("repurpose.listing_studio.body"))}</p>${latest ? `<div class="buyer-summary"><strong>${h(t("repurpose.listing_studio.buyer"))}</strong><span>${h(t("repurpose.listing_studio.files", { count: buyer?.customer_file_count || 0 }))}</span><span>${h(latest.marketplace_profile?.label || "")}</span></div><div class="mockup-grid">${mockups.map((item) => `<article><strong>${h(t(`repurpose.mockup.${item.type.replaceAll("-", "_")}`))}</strong><small>${item.width}×${item.height} · ${h(t("repurpose.listing_studio.actual"))}</small></article>`).join("")}</div>` : `<div class="empty-state">${h(t("repurpose.listing_studio.empty"))}</div>`}</section>`;
}


function validationPanel(product) {
  const report = product.validation;
  const passedKey = product.approved ? "repurpose.validate.approved" : "repurpose.validate.passed";
  return `<div class="repurpose-panel-stack"><div class="inline-actions"><button class="primary" type="button" data-action="repurpose-validate-product">${h(t("repurpose.validate.run"))}</button>${report?.valid && !product.stale && !product.approved ? `<button type="button" data-action="repurpose-approve-product">${h(t("common.approve"))}</button>` : ""}</div>${report ? `<section class="${report.valid ? "success-banner" : "warning-banner"}"><strong>${h(t(report.valid ? passedKey : "repurpose.validate.failed"))}</strong> ${h(t("repurpose.validate.counts", { blockers: report.blocker_count, warnings: report.warning_count }))}</section><div class="check-list">${(report.issues || []).map((issue) => `<div class="check-item"><span class="status-badge ${h(issue.severity)}">${h(t(`repurpose.severity.${issue.severity}`))}</span><strong>${h(issueMessage(issue))}</strong><small>${h(issueRemediation(issue))}</small><button type="button" data-action="repurpose-open-issue" data-tab="${h(issueTab(issue))}">${h(t("repurpose.validate.fix"))}</button></div>`).join("")}</div>` : `<div class="empty-state">${h(t("repurpose.validate.empty"))}</div>`}</div>`;
}


function publishPanel(product) {
  const health = model.health;
  const areas = health?.areas || [];
  return `<div class="repurpose-panel-stack"><section class="panel inset"><div class="section-heading"><div><span class="eyebrow">${h(t("repurpose.publish.eyebrow"))}</span><h3>${h(t("repurpose.publish.health"))}</h3><p>${h(t("repurpose.publish.health_body"))}</p></div><div class="inline-actions"><label>${h(t("repurpose.publish.quality_mode"))}<select id="repurpose-quality-mode"><option value="draft">${h(t("repurpose.quality.draft"))}</option><option value="production" selected>${h(t("repurpose.quality.production"))}</option><option value="premium">${h(t("repurpose.quality.premium"))}</option></select></label><button type="button" data-action="repurpose-product-health">${h(t("repurpose.publish.run_health"))}</button></div></div>${health ? `<div class="health-score"><strong>${health.score}</strong><span>/ 100 · ${h(t(`repurpose.health_status.${health.status}`))}</span></div><div class="health-area-grid">${areas.map((item) => `<article class="health-area ${h(item.status)}"><span>${h(t(`repurpose.health_area.${item.area}`))}</span><strong>${item.score}</strong><small>${h((item.reason_codes || []).join(" · ") || t("repurpose.health_area.clear"))}</small></article>`).join("")}</div>` : `<div class="empty-state">${h(t("repurpose.publish.health_empty"))}</div>`}</section>${validationPanel(product)}</div>`;
}


function exportPanel(product) {
  const ready = product.approved && product.validation?.valid && !product.stale;
  return `<div class="repurpose-panel-stack">${!ready ? banner("warning", "repurpose.export.not_ready") : `<div class="success-banner">${h(t("repurpose.export.ready"))}</div>`}<section class="info-banner"><strong>${h(t("repurpose.export.buyer_contents"))}</strong> ${h(product.revision.listing.contents.join(" · "))}</section><div class="inline-actions"><button type="button" data-action="repurpose-render-product" ${product.stale ? "disabled" : ""}>${h(t("repurpose.render.full"))}</button><button class="primary" type="button" data-action="repurpose-export-product" ${ready ? "" : "disabled"}>${h(t("common.export"))}</button></div><section class="panel inset"><h3>${h(t("repurpose.export.history"))}</h3>${(product.exports || []).map((item, index) => { const buyer = (item.files || []).find((file) => file.path === item.customer_archive); const marketplace = (item.files || []).find((file) => file.path === item.marketplace_archive); const base = `${productPath(currentProductId())}/exports/${encodeURIComponent(item.export_id)}/download`; return `<article class="export-summary"><strong>${h(t("repurpose.export.version", { number: product.exports.length - index }))}</strong><span>${h(localDate(item.created_at))}</span><span>${h(t("repurpose.export.file_summary", { count: (item.files || []).filter((file) => file.path.startsWith("customer_files/")).length, size: formatBytes(buyer?.size_bytes || 0) }))}</span><div class="inline-actions"><a class="button" href="${h(base)}?package=customer" download>${h(t("repurpose.export.download_customer"))}</a><a class="button" href="${h(base)}?package=marketplace" download>${h(t("repurpose.export.download_marketplace"))}${marketplace ? ` · ${h(formatBytes(marketplace.size_bytes))}` : ""}</a></div><details><summary>${h(t("repurpose.technical_details"))}</summary><code>${h(item.export_id)} · ${h(item.revision_id)}</code></details></article>`; }).join("") || `<p>${h(t("repurpose.export.empty"))}</p>`}</section></div>`;
}


function collectionsPanel() {
  const collections = model.overview.collections || [];
  const readyProducts = (model.overview.products || []).filter((item) => item.approved && !item.stale && item.exports.length);
  return `<div class="repurpose-panel-stack"><section class="panel"><h2>${h(t("repurpose.collections.title"))}</h2><div class="collection-grid">${collections.map((item) => `<article><h3>${h(item.name)}</h3><p>${h(templateName(model.recipes.design_templates.find((template) => template.template_id === item.design_template_id) || { template_id: item.design_template_id, display_name: item.design_template_id }))} · ${h(item.output_profiles.map(formatProfile).join(", "))}</p>${item.footer ? `<small>${h(item.footer)}</small>` : ""}</article>`).join("") || `<p>${h(t("repurpose.collections.empty"))}</p>`}</div><div class="field-grid three"><label>${h(t("repurpose.collections.name"))}<input id="repurpose-collection-name"></label><label>${h(t("repurpose.design.template"))}<select id="repurpose-collection-template">${model.recipes.design_templates.map((item) => `<option value="${h(item.template_id)}">${h(templateName(item))}</option>`).join("")}</select></label><label>${h(t("repurpose.design.footer"))}<input id="repurpose-collection-footer"></label></div><button type="button" data-action="repurpose-create-collection">${h(t("repurpose.collections.create"))}</button></section>${productLinesPanel()}<section class="panel"><h2>${h(t("repurpose.bundle.title"))}</h2><p>${h(t("repurpose.bundle.body"))}</p><label class="field-block">${h(t("repurpose.field.title"))}<input id="repurpose-bundle-title"></label><div class="choice-list">${readyProducts.map((item) => `<label><input class="repurpose-bundle-member" type="checkbox" value="${h(item.record.product_id)}"> ${h(item.record.title)}</label>`).join("") || `<p>${h(t("repurpose.bundle.empty"))}</p>`}</div><button class="primary" type="button" data-action="repurpose-create-bundle" ${readyProducts.length < 2 ? "disabled" : ""}>${h(t("repurpose.bundle.create"))}</button></section></div>`;
}


function productLinesPanel() {
  const lines = model.overview.engine?.product_lines || [];
  const products = model.overview.products || [];
  const themes = (model.recipes.design_templates || []).filter((item) => ["museum_archive", "documentary", "vintage_editorial", "modern_reference", "academic_clean", "illustrated_learning"].includes(item.template_id));
  return `<section class="panel"><span class="eyebrow">${h(t("repurpose.product_line.eyebrow"))}</span><h2>${h(t("repurpose.product_line.title"))}</h2><p>${h(t("repurpose.product_line.body"))}</p><div class="collection-grid">${lines.map((item) => `<article><h3>${h(item.name)}</h3><p>${h(templateName({ template_id: item.theme_id, display_name: item.theme_id }))} · ${h(t(`repurpose.audience.${item.audience}`))}</p><small>${h(t("repurpose.product_line.count", { count: item.product_ids.length }))}</small></article>`).join("") || `<p>${h(t("repurpose.product_line.empty"))}</p>`}</div><div class="field-grid three"><label>${h(t("repurpose.product_line.name"))}<input id="repurpose-line-name"></label><label>${h(t("repurpose.variant.theme"))}<select id="repurpose-line-theme">${themes.map((item) => `<option value="${h(item.template_id)}">${h(templateName(item))}</option>`).join("")}</select></label><label>${h(t("repurpose.variant.audience"))}<select id="repurpose-line-audience">${["general", "history_enthusiast", "student", "teacher", "younger_audience"].map((item) => `<option value="${item}">${h(t(`repurpose.audience.${item}`))}</option>`).join("")}</select></label></div><div class="choice-list">${products.map((item) => `<label><input class="repurpose-line-product" type="checkbox" value="${h(item.record.product_id)}"> ${h(item.record.title)}</label>`).join("")}</div><button type="button" data-action="repurpose-create-product-line" ${products.length ? "" : "disabled"}>${h(t("repurpose.product_line.create"))}</button></section>`;
}


function helpPanel() {
  const sections = ["knowledge", "recipes", "rights", "print", "listing", "stale", "export"];
  return `<div class="repurpose-help"><section class="panel"><h2>${h(t("repurpose.help.title"))}</h2><p>${h(t("repurpose.help.intro"))}</p></section>${sections.map((item) => `<article class="panel"><h3>${h(t(`repurpose.help.${item}.title`))}</h3><p>${h(t(`repurpose.help.${item}.body`))}</p></article>`).join("")}</div>`;
}


function tutorialPanel() {
  const step = model.tutorialStep;
  return `<aside class="repurpose-tutorial" role="dialog" aria-modal="false"><button class="icon-button" type="button" data-action="repurpose-tutorial-close" aria-label="${h(t("common.close"))}">×</button><span class="eyebrow">${h(t("repurpose.tutorial.progress", { step: step + 1, total: 8 }))}</span><h2>${h(t(`repurpose.tutorial.${step}.title`))}</h2><p>${h(t(`repurpose.tutorial.${step}.body`))}</p><button class="primary" type="button" data-action="repurpose-tutorial-next">${h(t(step === 7 ? "repurpose.tutorial.finish" : "common.next"))}</button></aside>`;
}


async function saveProduct() {
  const revision = model.selected.revision;
  const body = { expected_revision_id: revision.revision_id };
  const title = document.querySelector("#repurpose-product-title")?.value;
  if (title !== undefined) {
    body.title = title;
    body.language = document.querySelector("#repurpose-product-language")?.value;
    body.content_slots = [...document.querySelectorAll(".repurpose-slot")].map((node, index) => ({
      slot_id: node.dataset.slotId,
      title: node.querySelector(".slot-title").value,
      body: node.querySelector(".slot-body").value,
      enabled: node.querySelector(".slot-enabled").checked,
      order: index + 1,
      visual_revision_id: node.querySelector(".slot-visual").value.trim() || null,
      factual_override_confirmed: node.querySelector(".slot-override").checked,
    }));
    body.rights_confirmations = collectRightsConfirmations();
  }
  if (document.querySelector("#repurpose-design-template")) {
    body.design = { ...revision.design,
      template_id: document.querySelector("#repurpose-design-template").value,
      page_size: document.querySelector("#repurpose-page-size").value,
      text_density: document.querySelector("#repurpose-text-density").value,
      typography_scale: Number(document.querySelector("#repurpose-typography-scale").value),
      footer: document.querySelector("#repurpose-footer").value,
      image_crop: document.querySelector("#repurpose-image-crop").value,
    };
  }
  if (document.querySelector("#repurpose-listing-title")) {
    const tags = document.querySelector("#repurpose-listing-tags").value.split(",").map((item) => item.trim()).filter(Boolean);
    body.listing = { ...revision.listing,
      title: document.querySelector("#repurpose-listing-title").value,
      short_summary: document.querySelector("#repurpose-listing-summary").value,
      description: document.querySelector("#repurpose-listing-description").value,
      tags,
      keywords: tags,
      contents: document.querySelector("#repurpose-listing-contents").value.split("\n").map((item) => item.trim()).filter(Boolean),
      printing_instructions: document.querySelector("#repurpose-listing-printing").value,
      usage_notes: document.querySelector("#repurpose-listing-usage").value,
      ai_disclosure: document.querySelector("#repurpose-listing-disclosure").value,
      origin: "human_edited",
    };
  }
  return request(productPath(currentProductId()), { method: "PUT", body });
}


async function addKnowledge() {
  const title = document.querySelector("#repurpose-manual-title").value.trim();
  const body = document.querySelector("#repurpose-manual-body").value.trim();
  if (!title || !body) throw new Error(t("repurpose.error.manual_required"));
  await post(topicPath(model.topicId, "/repurpose/knowledge"), {
    expected_catalog_revision_id: model.knowledge.catalog_revision_id,
    item_type: document.querySelector("#repurpose-manual-type").value,
    title,
    body,
    short_body: body.slice(0, 240),
    language: document.querySelector("#repurpose-manual-language").value,
    date_label: document.querySelector("#repurpose-manual-date").value.trim() || null,
    answer: document.querySelector("#repurpose-manual-answer").value.trim() || null,
  });
}


async function createCollection() {
  await post(topicPath(model.topicId, "/repurpose/collections"), {
    name: document.querySelector("#repurpose-collection-name").value,
    design_template_id: document.querySelector("#repurpose-collection-template").value,
    footer: document.querySelector("#repurpose-collection-footer").value,
    output_profiles: ["A4_PDF", "US_LETTER_PDF"],
    listing_tone: "informative",
  });
}


async function createBundle() {
  model.selected = await post(topicPath(model.topicId, "/repurpose/bundles"), {
    title: document.querySelector("#repurpose-bundle-title").value,
    member_product_ids: [...document.querySelectorAll(".repurpose-bundle-member:checked")].map((item) => item.value),
  });
}


async function createProductLine() {
  const productIds = [...document.querySelectorAll(".repurpose-line-product:checked")].map((item) => item.value);
  if (!productIds.length) throw new Error(t("repurpose.product_line.products_required"));
  await post(topicPath(model.topicId, "/repurpose/product-lines"), {
    name: document.querySelector("#repurpose-line-name").value,
    product_ids: productIds,
    theme_id: document.querySelector("#repurpose-line-theme").value,
    audience: document.querySelector("#repurpose-line-audience").value,
  });
}


function variantFormPayload() {
  const revision = model.selected.revision;
  const mode = document.querySelector("#repurpose-variant-mode")?.value;
  const options = {};
  if (revision.recipe_id === "fact_card_set" && mode) options.card_mode = mode;
  if (revision.recipe_id === "fact_card_set") options.ordering = document.querySelector("#repurpose-variant-ordering")?.value || "master";
  if (revision.recipe_id === "timeline_poster" && mode) options.timeline_layout = mode;
  return {
    base_revision_id: revision.revision_id,
    language: revision.language.startsWith("ru") ? "ru" : "en",
    page_size: document.querySelector("#repurpose-variant-page-size").value,
    content_count: Number(document.querySelector("#repurpose-variant-count").value),
    audience: document.querySelector("#repurpose-variant-audience").value,
    theme_id: document.querySelector("#repurpose-variant-theme").value,
    density: document.querySelector("#repurpose-variant-density").value,
    marketplace_profile: document.querySelector("#repurpose-variant-marketplace").value,
    options,
    overrides: [],
  };
}


function productVariants() {
  return (model.overview?.engine?.variants || []).filter(
    (item) => item.product_id === model.selected?.record?.product_id
      && item.base_revision_id === model.selected?.revision?.revision_id,
  );
}


function activeVariant() {
  return productVariants().find((item) => item.variant_id === model.activeVariantId) || null;
}


function moveSlot(node, direction) {
  if (!node) return;
  if (direction < 0 && node.previousElementSibling) node.parentNode.insertBefore(node, node.previousElementSibling);
  if (direction > 0 && node.nextElementSibling) node.parentNode.insertBefore(node.nextElementSibling, node);
}


function productPath(productId) {
  return topicPath(model.topicId, `/repurpose/products/${encodeURIComponent(productId)}`);
}


function currentProductId() { return model.selected.record.product_id; }
function currentRevisionId() { return model.selected.revision.revision_id; }
function post(path, body) { return request(path, { method: "POST", body }); }
function metric(key, value) { return `<article><strong>${Number(value || 0)}</strong><span>${h(t(key))}</span></article>`; }
function banner(kind, key) { return `<div class="${kind}-banner">${h(t(key))}</div>`; }
async function loadKnowledgePage() {
  const filters = model.knowledgeFilters;
  const query = new URLSearchParams({
    offset: String(filters.offset),
    limit: String(model.knowledgePageSize),
  });
  if (filters.query) query.set("query", filters.query);
  if (filters.itemType) query.set("item_type", filters.itemType);
  if (filters.reviewState) query.set("review_state", filters.reviewState);
  model.knowledge = await request(
    topicPath(model.topicId, `/repurpose/knowledge?${query.toString()}`),
  );
}
function creationCollectionPicker() {
  const collections = model.overview?.collections || [];
  if (!collections.length) return "";
  return `<label class="field-block collection-picker">${h(t("repurpose.collections.apply"))}<select id="repurpose-create-collection"><option value="">${h(t("repurpose.collections.none"))}</option>${collections.map((item) => `<option value="${h(item.collection_id)}">${h(item.name)}</option>`).join("")}</select></label>`;
}
function recipeName(item) {
  return translated(`repurpose.recipe.${item.recipe_id}.name`, item.display_name || item.recipe_id);
}
function recipeDescription(item) {
  return translated(`repurpose.recipe.${item.recipe_id}.description`, item.description || "");
}
function templateName(item) {
  return translated(`repurpose.template.${item.template_id}.name`, item.display_name || item.template_id);
}
function translated(key, fallback, params = {}) {
  const value = t(key, params);
  return value.startsWith("⟦") ? fallback : value;
}
function reasonText(reason) {
  if (reason.code === "verified_items") {
    return t("repurpose.reason.verified_items", { count: reason.count });
  }
  if (reason.code === "reusable_visuals") {
    return t("repurpose.reason.reusable_visuals", { count: reason.count });
  }
  if (reason.code === "candidates_require_review") {
    return t("repurpose.reason.candidates_require_review", { count: reason.count });
  }
  if (reason.code === "minimum_items_required") {
    return t("repurpose.reason.minimum_items_required", { count: reason.count });
  }
  return translated(`repurpose.reason.${reason.code}`, reason.code);
}
function healthSummary(product) {
  const report = product.validation;
  const kind = product.stale || (report && !report.valid) ? "warning" : report ? "success" : "info";
  const key = product.stale
    ? "repurpose.health.stale"
    : product.approved
    ? "repurpose.health.approved"
    : report?.valid
    ? "repurpose.health.ready"
    : report
    ? "repurpose.health.blocked"
    : "repurpose.health.not_checked";
  return `<section class="product-health ${kind}-banner" role="status"><strong>${h(t("repurpose.health.title"))}</strong> ${h(t(key, { blockers: report?.blocker_count || 0, warnings: report?.warning_count || 0 }))}</section>`;
}
function issueMessage(issue) {
  return translated(
    `repurpose.issue.${issue.code}`,
    issue.message,
    { target: issue.target || "", setting: issue.target || "" },
  );
}
function issueRemediation(issue) {
  return translated(
    `repurpose.issue.${issue.code}.remediation`,
    issue.remediation || issue.target || "",
    { target: issue.target || "" },
  );
}
function issueTab(issue) {
  if (String(issue.code).startsWith("listing_") || issue.target === "listing") return "listing";
  if (String(issue.code).startsWith("visual_")) return "content";
  if (issue.code === "unsupported_design_setting") return "design";
  if (issue.code === "text_overflow" || issue.code === "print_dimensions") return "design";
  return "content";
}
function formatProfile(profile) {
  return translated(`repurpose.format.${String(profile).toLowerCase()}`, profile);
}
function formatBytes(value) {
  const bytes = Number(value || 0);
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
function localDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value || "");
  return new Intl.DateTimeFormat(getLocale() === "ru" ? "ru-RU" : "en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}
function collectRightsConfirmations() {
  const confirmations = {};
  for (const node of document.querySelectorAll(".repurpose-slot")) {
    const visualId = node.querySelector(".slot-visual").value.trim();
    if (visualId) confirmations[visualId] = Boolean(confirmations[visualId] || node.querySelector(".slot-rights").checked);
  }
  return confirmations;
}
function visualSelect(current, disabled = "") {
  const values = [...new Set((model.knowledge?.items || []).flatMap((item) => item.visual_refs || []))];
  if (current && !values.includes(current)) values.unshift(current);
  return `<select class="slot-visual" data-dirty="true" ${disabled}><option value="">${h(t("repurpose.visual.none"))}</option>${values.map((value, index) => `<option value="${h(value)}" ${value === current ? "selected" : ""}>${h(t("repurpose.visual.option", { number: index + 1 }))}</option>`).join("")}</select>`;
}
function h(value) { return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;"); }
function writeTutorial(value) { localStorage.setItem(TUTORIAL_KEY, JSON.stringify(value)); }
function resumableTutorialStep() {
  try {
    const saved = JSON.parse(localStorage.getItem(TUTORIAL_KEY) || "null");
    return saved && saved.completed === false && Number.isInteger(saved.step)
      ? Math.max(0, Math.min(7, saved.step))
      : null;
  } catch {
    return null;
  }
}
