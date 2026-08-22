# ADR-002: Repurpose Studio as a project-scoped product domain

- Status: accepted for Step 22
- Date: 2026-08-22
- Source baseline: `Development-step-21-ux-localization-guided-workflow` at `221957f3ca86cf44a94755641d11a6c4f1d86455`

## Context

ToYouGen already has a canonical video workflow, immutable text artifact revisions,
approval pointers, quality reports, versioned visual assets, managed runtime roots,
persistent jobs, and immutable video exports. It also has legacy `etsy` pipeline steps
that convert `script.txt` into Markdown and PDF. Those steps are CLI compatibility
surfaces, not a suitable product model for reusable digital products.

Step 22 needs project knowledge, multiple independently versioned products, reusable
recipes, print rendering, marketplace listing data, bundles, and historical exports.
These objects have different lifecycles from canonical video artifacts and must never
become a required video-production gate.

## Decision

Create a first-class `repurpose` domain with four layers:

1. `core.domain.repurpose` owns strict, typed value objects, recipes, design tokens,
   marketplace profiles, validation issues, and revision contracts.
2. `core.application.repurpose` owns knowledge extraction, recommendations, product
   commands, builders, validation, rendering orchestration, listing generation,
   bundles, and export orchestration.
3. `core.infrastructure.storage.repurpose_store` owns project-scoped persistence below
   the managed output root and uses the existing containment and atomic-publication
   helpers.
4. The local HTTP adapter and browser module remain thin command and presentation
   surfaces.

The canonical workflow remains:

`Project -> Research -> Write -> Review -> Produce -> Render -> Deliver`

Repurpose is shown as an optional post-production workspace outside that stage graph.
Its readiness does not affect video readiness.

## Persistence and revision decision

Repurpose uses immutable knowledge and product revision records plus small atomic
pointers. This follows the existing artifact revision pattern without forcing product
families into the closed `ArtifactKind` enum, whose semantics and dependency graph are
specific to the text factory.

Each product revision binds exact upstream artifact revision IDs and content hashes.
Current stale state is derived by comparing those bindings with the current approved
artifact, quality-report, and visual evidence. This gives truthful state after restart
and after any missed event; no browser-maintained optimistic stale flag is trusted.
Approved product pointers never rewrite historical revisions.

## Source of truth

Protected project source-of-truth:

- knowledge revisions and review decisions;
- product records, immutable product revisions, and approval pointers;
- selected knowledge and visual revision IDs;
- design and page configuration;
- listing edits and origin metadata;
- rights confirmations;
- collection presets;
- export and bundle manifests.

Rebuildable data:

- bounded browser previews;
- low-resolution page images;
- temporary render and ZIP staging directories;
- derived thumbnails.

Project source-of-truth remains below the managed project output directory so the
existing project backup/restore traversal preserves it. Immutable export packages live
below the configured export root and are included when exports are selected for backup.
The existing storage policy already protects project output and export classes.

## Factual safety

Deterministic extraction promotes only supported fact-check results to verified facts.
Heuristic entities and dates that are not backed by supported evidence remain review
candidates. Product export is fail-closed for unreviewed factual slots unless the
revision contains an explicit, persisted override acknowledgement. Every derived slot
retains knowledge, claim, source, scene, script revision, and visual references.

AI assistance is optional. Step 22 has no paid-provider dependency. Deterministic
knowledge extraction, product copy, listing templates, rendering, validation, and
exports all work offline. A future provider adapter must use the existing provider,
consent, cost, secret, and persisted-evidence contracts.

## Rendering decision

Use the already locked Pillow and fpdf2 dependencies. Backend rendering is authoritative;
browser HTML is only an editor and preview shell. Output is sRGB and optimized for home
printing. Step 22 does not claim CMYK or professional press-ready color management.

Render manifests record recipe, design, output profile, source revision hashes, font
identity, page geometry, and file hashes. A4, US Letter, individual 300-DPI card PNGs,
and bounded preview PNG/JPG outputs are supported. Effective image DPI, safe area, text
fit, file signatures, and page counts are validated.

## Marketplace decision

Etsy is a versioned marketplace profile, not the domain name. Limits and warnings are
centralized in the profile and explicitly labelled as local configured rules rather
than live marketplace truth. Step 22 performs no Etsy authentication, scraping, direct
publishing, sales analytics, or ranking claims.

## Legacy compatibility

`core/production/products/etsy/generate_markdown.py` and `generate_pdf.py` remain
unchanged pipeline producers. The existing `--product etsy` and `--product all` CLI
contracts keep their historical behavior. Repurpose Studio does not consume or replace
their output. Documentation labels them as legacy document exports.

## Consequences

- Existing Step 21 projects require no destructive schema migration.
- Repurpose storage is additive and self-versioned.
- Product stale state is independently truthful and cannot block video delivery.
- Historical exports remain immutable when upstream material changes.
- Future Gumroad, Shopify, Teachers Pay Teachers, carousel, and lead-magnet profiles can
  reuse the same products without adopting Etsy terminology.
- A full freeform graphics editor, live marketplace integration, automatic legal
  judgement, and provider-driven semantic verification remain out of scope.
