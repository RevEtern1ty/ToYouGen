import { request, topicPath } from "./api.js";
import { t } from "./i18n.js";


const TUTORIAL_KEY = "toyougen.repurposeGuide.v1";
const model = {
  topicId: null,
  tab: "overview",
  editorTab: "content",
  overview: null,
  recipes: null,
  knowledge: null,
  selected: null,
  preview: null,
  tutorialStep: null,
};


export async function loadRepurposeStudio(topicId, { force = false } = {}) {
  if (model.topicId !== topicId) {
    model.topicId = topicId;
    model.tab = "overview";
    model.editorTab = "content";
    model.selected = null;
    model.preview = null;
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
    model.knowledge = await request(topicPath(topicId, "/repurpose/knowledge?limit=500"));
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


export async function handleRepurposeAction(action, button, { render, toast }) {
  if (!action.startsWith("repurpose-")) return false;
  const topic = model.topicId;
  if (action === "repurpose-tab") {
    model.tab = button.dataset.tab;
    if (model.tab === "knowledge" && model.overview.knowledge && !model.knowledge) {
      model.knowledge = await request(topicPath(topic, "/repurpose/knowledge?limit=500"));
    }
  } else if (action === "repurpose-close-product") {
    model.selected = null;
    model.preview = null;
    model.editorTab = "content";
  } else if (action === "repurpose-editor-tab") {
    model.editorTab = button.dataset.tab;
  } else if (action === "repurpose-analyze") {
    const payload = await post(topicPath(topic, "/repurpose/analyze"), {});
    model.knowledge = { ...payload.result, catalog_revision_id: payload.result.revision_id };
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.analyzed"), "success");
  } else if (action === "repurpose-create-product") {
    model.selected = await post(topicPath(topic, "/repurpose/products"), {
      recipe_id: button.dataset.recipeId,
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
  } else if (action === "repurpose-select-revision") {
    model.selected = await request(`${productPath(button.dataset.productId)}?revision_id=${encodeURIComponent(button.dataset.revisionId)}`);
    model.preview = null;
  } else if (action === "repurpose-save-product") {
    model.selected = await saveProduct();
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.saved"), "success");
  } else if (action === "repurpose-duplicate-product") {
    model.selected = await post(`${productPath(currentProductId())}/duplicate`, {});
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.duplicated"), "success");
  } else if (action === "repurpose-preview-product") {
    const payload = await post(`${productPath(currentProductId())}/preview`, {
      revision_id: currentRevisionId(),
      profile: document.querySelector("#repurpose-preview-profile")?.value || "A4_PDF",
    });
    model.preview = payload.result;
    model.editorTab = "preview";
  } else if (action === "repurpose-validate-product") {
    const payload = await post(`${productPath(currentProductId())}/validate`, {
      revision_id: currentRevisionId(),
    });
    model.selected = await request(productPath(currentProductId()));
    model.editorTab = "validate";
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
    });
    toast(t("repurpose.toast.rendered"), "success");
  } else if (action === "repurpose-export-product") {
    await post(`${productPath(currentProductId())}/export`, {
      expected_revision_id: currentRevisionId(),
    });
    model.selected = await request(productPath(currentProductId()));
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.exported"), "success");
  } else if (action === "repurpose-review-knowledge") {
    await post(topicPath(topic, `/repurpose/knowledge/${encodeURIComponent(button.dataset.knowledgeId)}/review`), {
      expected_catalog_revision_id: model.knowledge.catalog_revision_id,
      decision: button.dataset.decision,
    });
    await loadRepurposeStudio(topic, { force: true });
  } else if (action === "repurpose-add-knowledge") {
    await addKnowledge();
    await loadRepurposeStudio(topic, { force: true });
  } else if (action === "repurpose-create-collection") {
    await createCollection();
    await loadRepurposeStudio(topic, { force: true });
    toast(t("repurpose.toast.collection"), "success");
  } else if (action === "repurpose-create-bundle") {
    await createBundle();
    await loadRepurposeStudio(topic, { force: true });
    model.tab = "products";
    toast(t("repurpose.toast.bundle"), "success");
  } else if (action === "repurpose-move-slot") {
    moveSlot(button.closest(".repurpose-slot"), Number(button.dataset.direction));
    return true;
  } else if (action === "repurpose-tutorial-start") {
    model.tutorialStep = 0;
    writeTutorial({ step: 0, completed: false });
  } else if (action === "repurpose-tutorial-next") {
    const next = model.tutorialStep + 1;
    if (next >= 4) {
      model.tutorialStep = null;
      writeTutorial({ step: 3, completed: true });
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
      <div class="repurpose-recipe-grid">${recommendations.map(recommendationCard).join("") || `<p>${h(t("repurpose.empty.recommendations"))}</p>`}</div>
    </section>
    <section class="info-banner"><strong>${h(t("repurpose.marketplace.title"))}</strong> ${h(t("repurpose.marketplace.offline"))}</section>
  </div>`;
}


function recommendationCard(item) {
  return `<article class="repurpose-recipe-card fit-${h(item.fit)}">
    <div><span class="status-badge ${h(item.fit)}">${h(t(`repurpose.fit.${item.fit}`))}</span><span class="eyebrow">${h(t(`repurpose.family.${item.family}`))}</span></div>
    <h3>${h(item.display_name)}</h3><p>${h(item.description)}</p>
    <ul>${(item.reasons || []).map((reason) => `<li>${h(reason)}</li>`).join("")}</ul>
    <button class="primary" type="button" data-action="repurpose-create-product" data-recipe-id="${h(item.recipe_id)}" ${item.fit === "unavailable" ? "disabled" : ""}>${h(t("repurpose.create_from_recipe"))}</button>
  </article>`;
}


function knowledgePanel() {
  if (!model.knowledge) return `<section class="empty-state"><h2>${h(t("repurpose.empty.knowledge.title"))}</h2><button class="primary" type="button" data-action="repurpose-analyze">${h(t("repurpose.analyze"))}</button></section>`;
  const items = model.knowledge.items || [];
  return `<div class="repurpose-panel-stack">
    <section class="panel"><div class="section-heading"><div><h2>${h(t("repurpose.knowledge.title"))}</h2><p>${h(t("repurpose.knowledge.provenance"))}</p></div><span class="mono">${h(model.knowledge.catalog_revision_id)}</span></div>
      <div class="repurpose-knowledge-list">${items.map((item) => `<article class="repurpose-knowledge-item">
        <div><span class="status-badge ${h(item.verification_status)}">${h(t(`repurpose.verification.${item.verification_status}`))}</span><span class="eyebrow">${h(t(`repurpose.knowledge_type.${item.type}`))}</span></div>
        <h3>${h(item.title)}</h3><p>${h(item.short_body)}</p>
        <details><summary>${h(t("repurpose.provenance"))}</summary><code>${h((item.claim_refs || []).join(", ") || item.origin_hash)}</code></details>
        ${item.approval_status === "needs_review" ? `<div class="inline-actions"><button type="button" data-action="repurpose-review-knowledge" data-knowledge-id="${h(item.knowledge_id)}" data-decision="approve">${h(t("common.approve"))}</button><button class="danger" type="button" data-action="repurpose-review-knowledge" data-knowledge-id="${h(item.knowledge_id)}" data-decision="reject">${h(t("repurpose.reject"))}</button></div>` : ""}
      </article>`).join("") || `<p>${h(t("repurpose.empty.knowledge.body"))}</p>`}</div>
    </section>
    <section class="panel"><h2>${h(t("repurpose.knowledge.manual.title"))}</h2><div class="field-grid three">
      <label>${h(t("repurpose.knowledge.manual.type"))}<select id="repurpose-manual-type">${["fact", "event", "person", "place", "concept", "question"].map((value) => `<option value="${value}">${h(t(`repurpose.knowledge_type.${value}`))}</option>`).join("")}</select></label>
      <label>${h(t("repurpose.field.title"))}<input id="repurpose-manual-title" maxlength="160"></label>
      <label>${h(t("repurpose.field.language"))}<input id="repurpose-manual-language" value="en" maxlength="32"></label>
    </div><label class="field-block">${h(t("repurpose.field.body"))}<textarea id="repurpose-manual-body" rows="3"></textarea></label><button class="primary" type="button" data-action="repurpose-add-knowledge">${h(t("repurpose.knowledge.manual.add"))}</button></section>
  </div>`;
}


function productsPanel() {
  const products = model.overview.products || [];
  if (model.selected) return productEditor(products);
  return `<div class="repurpose-library"><aside class="panel"><h2>${h(t("repurpose.products.title"))}</h2><div class="product-list">${products.map(productButton).join("") || `<p>${h(t("repurpose.products.empty"))}</p>`}</div></aside>
    <section class="panel"><h2>${h(t("repurpose.recipes.title"))}</h2><div class="repurpose-recipe-grid">${(model.recipes.recipes || []).filter((item) => item.family !== "bundle").map((item) => `<article class="repurpose-recipe-card"><span class="eyebrow">${h(t(`repurpose.family.${item.family}`))}</span><h3>${h(item.display_name)}</h3><p>${h(item.description)}</p><button type="button" data-action="repurpose-create-product" data-recipe-id="${h(item.recipe_id)}">${h(t("repurpose.create_from_recipe"))}</button></article>`).join("")}</div></section></div>`;
}


function productButton(item) {
  return `<button class="product-library-item" type="button" data-action="repurpose-select-product" data-product-id="${h(item.record.product_id)}"><strong>${h(item.record.title)}</strong><span>${h(t(`repurpose.family.${item.record.family}`))}</span><span class="status-badge ${h(item.effective_status)}">${h(t(`repurpose.status.${item.effective_status}`))}</span></button>`;
}


function productEditor(products) {
  const product = model.selected;
  const revision = product.revision;
  const tabs = ["content", "design", "preview", "listing", "validate", "export"];
  return `<div class="repurpose-library"><aside class="panel product-sidebar"><button type="button" data-action="repurpose-close-product">${h(t("common.back"))}</button><h2>${h(t("repurpose.products.title"))}</h2>${products.map(productButton).join("")}</aside>
    <section class="panel product-editor">
      <div class="section-heading"><div><span class="eyebrow">${h(revision.recipe_id)} v${revision.recipe_version}</span><h2>${h(revision.title)}</h2><p class="mono">${h(revision.revision_id)}</p></div><div class="inline-actions"><span class="status-badge ${h(product.effective_status)}">${h(t(`repurpose.status.${product.effective_status}`))}</span><button type="button" data-action="repurpose-duplicate-product">${h(t(product.stale ? "repurpose.rebuild_current" : "repurpose.duplicate"))}</button></div></div>
      <details class="revision-history"><summary>${h(t("repurpose.revisions"))} (${product.record.revision_ids.length})</summary><div class="inline-actions">${product.record.revision_ids.map((revisionId) => `<button type="button" data-action="repurpose-select-revision" data-product-id="${h(product.record.product_id)}" data-revision-id="${h(revisionId)}" class="${revisionId === revision.revision_id ? "active" : ""}">${h(revisionId)}</button>`).join("")}</div></details>
      ${!product.current ? banner("warning", "repurpose.historical") : ""}
      ${product.stale ? banner("warning", "repurpose.stale.product") : ""}
      <nav class="repurpose-editor-tabs">${tabs.map((tab) => `<button type="button" data-action="repurpose-editor-tab" data-tab="${tab}" class="${model.editorTab === tab ? "active" : ""}">${h(t(`repurpose.editor.${tab}`))}</button>`).join("")}</nav>
      ${model.editorTab === "content" ? contentEditor(revision, product.current) : ""}
      ${model.editorTab === "design" ? designEditor(revision, product.current) : ""}
      ${model.editorTab === "preview" ? previewEditor(revision) : ""}
      ${model.editorTab === "listing" ? listingEditor(revision, product.current) : ""}
      ${model.editorTab === "validate" ? validationPanel(product) : ""}
      ${model.editorTab === "export" ? exportPanel(product) : ""}
    </section></div>`;
}


function contentEditor(revision, editable = true) {
  if (revision.family === "bundle") return `<section class="repurpose-panel-stack"><h3>${h(t("repurpose.bundle.members"))}</h3>${revision.member_revisions.map((item) => `<code>${h(item.product_id)} @ ${h(item.revision_id)}</code>`).join("")}</section>`;
  return `<div class="repurpose-panel-stack"><div class="field-grid"><label>${h(t("repurpose.field.title"))}<input id="repurpose-product-title" value="${h(revision.title)}" maxlength="160"></label><label>${h(t("repurpose.field.language"))}<input id="repurpose-product-language" value="${h(revision.language)}" maxlength="32"></label></div>
    <div id="repurpose-slots">${revision.content_slots.map((slot) => `<article class="repurpose-slot" data-slot-id="${h(slot.slot_id)}" data-original-body="${h(slot.original_body)}"><div class="slot-order"><button type="button" data-action="repurpose-move-slot" data-direction="-1" aria-label="${h(t("repurpose.move_up"))}">↑</button><button type="button" data-action="repurpose-move-slot" data-direction="1" aria-label="${h(t("repurpose.move_down"))}">↓</button><label><input class="slot-enabled" type="checkbox" ${slot.enabled ? "checked" : ""}> ${h(t("repurpose.enabled"))}</label></div><label>${h(t("repurpose.field.title"))}<input class="slot-title" value="${h(slot.title)}"></label><label>${h(t("repurpose.field.body"))}<textarea class="slot-body" rows="3">${h(slot.body)}</textarea></label><div class="field-grid"><label>${h(t("repurpose.visual_revision"))}${visualSelect(slot.visual_revision_id)}</label><label><input class="slot-rights" type="checkbox" ${revision.rights_confirmations[slot.visual_revision_id] ? "checked" : ""}> ${h(t("repurpose.rights_confirm"))}</label><label><input class="slot-override" type="checkbox" ${slot.provenance.explicit_factual_override ? "checked" : ""}> ${h(t("repurpose.factual_override"))}</label></div><details><summary>${h(t("repurpose.provenance"))}</summary><code>${h(slot.knowledge_id)} · ${h((slot.provenance.claim_refs || []).join(", "))}</code></details></article>`).join("")}</div>
    ${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}</div>`;
}


function designEditor(revision, editable = true) {
  const design = revision.design;
  return `<div class="repurpose-panel-stack"><div class="field-grid three"><label>${h(t("repurpose.design.template"))}<select id="repurpose-design-template">${model.recipes.design_templates.map((item) => `<option value="${h(item.template_id)}" ${item.template_id === design.template_id ? "selected" : ""}>${h(item.display_name)}</option>`).join("")}</select></label><label>${h(t("repurpose.design.page_size"))}<select id="repurpose-page-size"><option value="A4" ${design.page_size === "A4" ? "selected" : ""}>A4</option><option value="US_LETTER" ${design.page_size === "US_LETTER" ? "selected" : ""}>US Letter</option></select></label><label>${h(t("repurpose.design.text_density"))}<select id="repurpose-text-density">${["airy", "comfortable", "compact"].map((item) => `<option value="${item}" ${item === design.text_density ? "selected" : ""}>${h(t(`repurpose.density.${item}`))}</option>`).join("")}</select></label><label>${h(t("repurpose.design.typography"))}<input id="repurpose-typography-scale" type="number" min="0.75" max="1.35" step="0.05" value="${design.typography_scale}"></label><label>${h(t("repurpose.design.footer"))}<input id="repurpose-footer" maxlength="120" value="${h(design.footer)}"></label><label>${h(t("repurpose.design.image_crop"))}<select id="repurpose-image-crop">${["cover", "contain", "none"].map((item) => `<option value="${item}" ${item === design.image_crop ? "selected" : ""}>${h(t(`repurpose.crop.${item}`))}</option>`).join("")}</select></label></div><div class="info-banner">${h(t("repurpose.design.authoritative"))}</div>${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}</div>`;
}


function previewEditor() {
  return `<div class="repurpose-preview-layout"><div class="preview-toolbar"><select id="repurpose-preview-profile"><option>A4_PDF</option><option>US_LETTER_PDF</option></select><button class="primary" type="button" data-action="repurpose-preview-product">${h(t("repurpose.preview.generate"))}</button></div>${model.preview ? `<figure class="repurpose-preview"><img src="${h(model.preview.content_url)}" alt="${h(t("repurpose.preview.alt"))}"><figcaption>${h(model.preview.profile)} · ${model.preview.width}×${model.preview.height}${model.preview.overflow ? ` · ${h(t("repurpose.preview.overflow"))}` : ""}</figcaption></figure>` : `<div class="empty-state">${h(t("repurpose.preview.empty"))}</div>`}</div>`;
}


function listingEditor(revision, editable = true) {
  const listing = revision.listing;
  return `<div class="repurpose-panel-stack"><div class="info-banner">${h(t("repurpose.marketplace.offline"))}</div><label class="field-block">${h(t("repurpose.listing.title"))}<input id="repurpose-listing-title" maxlength="140" value="${h(listing.title)}"></label><label class="field-block">${h(t("repurpose.listing.summary"))}<input id="repurpose-listing-summary" value="${h(listing.short_summary)}"></label><label class="field-block">${h(t("repurpose.listing.description"))}<textarea id="repurpose-listing-description" rows="8">${h(listing.description)}</textarea></label><label class="field-block">${h(t("repurpose.listing.tags"))}<input id="repurpose-listing-tags" value="${h(listing.tags.join(", "))}"></label><label class="field-block">${h(t("repurpose.listing.disclosure"))}<textarea id="repurpose-listing-disclosure" rows="2">${h(listing.ai_disclosure)}</textarea></label>${editable ? `<button class="primary" type="button" data-action="repurpose-save-product">${h(t("common.save"))}</button>` : ""}</div>`;
}


function validationPanel(product) {
  const report = product.validation;
  return `<div class="repurpose-panel-stack"><div class="inline-actions"><button class="primary" type="button" data-action="repurpose-validate-product">${h(t("repurpose.validate.run"))}</button>${report?.valid && !product.stale && !product.approved ? `<button type="button" data-action="repurpose-approve-product">${h(t("common.approve"))}</button>` : ""}</div>${report ? `<section class="${report.valid ? "success-banner" : "warning-banner"}"><strong>${h(t(report.valid ? "repurpose.validate.passed" : "repurpose.validate.failed"))}</strong> ${report.blocker_count} ${h(t("repurpose.validate.blockers"))}, ${report.warning_count} ${h(t("repurpose.validate.warnings"))}</section><div class="check-list">${(report.issues || []).map((issue) => `<div class="check-item"><span class="status-badge ${h(issue.severity)}">${h(t(`repurpose.severity.${issue.severity}`))}</span><strong>${h(issue.message)}</strong><small>${h(issue.remediation || issue.target || "")}</small></div>`).join("")}</div>` : `<div class="empty-state">${h(t("repurpose.validate.empty"))}</div>`}</div>`;
}


function exportPanel(product) {
  const ready = product.approved && product.validation?.valid && !product.stale;
  return `<div class="repurpose-panel-stack">${!ready ? banner("warning", "repurpose.export.not_ready") : `<div class="success-banner">${h(t("repurpose.export.ready"))}</div>`}<div class="inline-actions"><button type="button" data-action="repurpose-render-product" ${product.stale ? "disabled" : ""}>${h(t("repurpose.render.full"))}</button><button class="primary" type="button" data-action="repurpose-export-product" ${ready ? "" : "disabled"}>${h(t("common.export"))}</button></div><section class="panel inset"><h3>${h(t("repurpose.export.history"))}</h3>${(product.exports || []).map((item) => `<div class="check-item"><strong>${h(item.export_id)}</strong><span>${h(item.created_at)}</span><span class="mono">${h(item.revision_id)}</span><a class="button" href="${h(productPath(currentProductId()))}/exports/${encodeURIComponent(item.export_id)}/download" download>${h(t("repurpose.export.download"))}</a></div>`).join("") || `<p>${h(t("repurpose.export.empty"))}</p>`}</section></div>`;
}


function collectionsPanel() {
  const collections = model.overview.collections || [];
  const readyProducts = (model.overview.products || []).filter((item) => item.approved && !item.stale && item.exports.length);
  return `<div class="repurpose-panel-stack"><section class="panel"><h2>${h(t("repurpose.collections.title"))}</h2><div class="collection-grid">${collections.map((item) => `<article><h3>${h(item.name)}</h3><p>${h(item.design_template_id)} · ${h(item.output_profiles.join(", "))}</p></article>`).join("") || `<p>${h(t("repurpose.collections.empty"))}</p>`}</div><div class="field-grid three"><label>${h(t("repurpose.collections.name"))}<input id="repurpose-collection-name"></label><label>${h(t("repurpose.design.template"))}<select id="repurpose-collection-template">${model.recipes.design_templates.map((item) => `<option value="${h(item.template_id)}">${h(item.display_name)}</option>`).join("")}</select></label><label>${h(t("repurpose.design.footer"))}<input id="repurpose-collection-footer"></label></div><button type="button" data-action="repurpose-create-collection">${h(t("repurpose.collections.create"))}</button></section><section class="panel"><h2>${h(t("repurpose.bundle.title"))}</h2><p>${h(t("repurpose.bundle.body"))}</p><label class="field-block">${h(t("repurpose.field.title"))}<input id="repurpose-bundle-title"></label><div class="choice-list">${readyProducts.map((item) => `<label><input class="repurpose-bundle-member" type="checkbox" value="${h(item.record.product_id)}"> ${h(item.record.title)} <span class="mono">${h(item.revision_id)}</span></label>`).join("") || `<p>${h(t("repurpose.bundle.empty"))}</p>`}</div><button class="primary" type="button" data-action="repurpose-create-bundle" ${readyProducts.length < 2 ? "disabled" : ""}>${h(t("repurpose.bundle.create"))}</button></section></div>`;
}


function helpPanel() {
  const sections = ["knowledge", "recipes", "rights", "print", "listing", "stale", "export"];
  return `<div class="repurpose-help"><section class="panel"><h2>${h(t("repurpose.help.title"))}</h2><p>${h(t("repurpose.help.intro"))}</p></section>${sections.map((item) => `<article class="panel"><h3>${h(t(`repurpose.help.${item}.title`))}</h3><p>${h(t(`repurpose.help.${item}.body`))}</p></article>`).join("")}</div>`;
}


function tutorialPanel() {
  const step = model.tutorialStep;
  return `<aside class="repurpose-tutorial" role="dialog" aria-modal="false"><button class="icon-button" type="button" data-action="repurpose-tutorial-close" aria-label="${h(t("common.close"))}">×</button><span class="eyebrow">${h(t("repurpose.tutorial.progress", { step: step + 1, total: 4 }))}</span><h2>${h(t(`repurpose.tutorial.${step}.title`))}</h2><p>${h(t(`repurpose.tutorial.${step}.body`))}</p><button class="primary" type="button" data-action="repurpose-tutorial-next">${h(t(step === 3 ? "repurpose.tutorial.finish" : "common.next"))}</button></aside>`;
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
function collectRightsConfirmations() {
  const confirmations = {};
  for (const node of document.querySelectorAll(".repurpose-slot")) {
    const visualId = node.querySelector(".slot-visual").value.trim();
    if (visualId) confirmations[visualId] = Boolean(confirmations[visualId] || node.querySelector(".slot-rights").checked);
  }
  return confirmations;
}
function visualSelect(current) {
  const values = [...new Set((model.knowledge?.items || []).flatMap((item) => item.visual_refs || []))];
  if (current && !values.includes(current)) values.unshift(current);
  return `<select class="slot-visual"><option value="">${h(t("repurpose.visual.none"))}</option>${values.map((value) => `<option value="${h(value)}" ${value === current ? "selected" : ""}>${h(value)}</option>`).join("")}</select>`;
}
function h(value) { return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;"); }
function writeTutorial(value) { localStorage.setItem(TUTORIAL_KEY, JSON.stringify(value)); }
function resumableTutorialStep() {
  try {
    const saved = JSON.parse(localStorage.getItem(TUTORIAL_KEY) || "null");
    return saved && saved.completed === false && Number.isInteger(saved.step)
      ? Math.max(0, Math.min(3, saved.step))
      : null;
  } catch {
    return null;
  }
}
