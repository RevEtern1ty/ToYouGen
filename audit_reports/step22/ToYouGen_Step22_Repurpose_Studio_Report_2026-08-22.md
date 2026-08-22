# ToYouGen Step 22 - Repurpose Studio Audit Report

- Audit date: 2026-08-22
- Source branch: `Development-step-21-ux-localization-guided-workflow`
- Verified source HEAD: `221957f3ca86cf44a94755641d11a6c4f1d86455`
- Target branch: `Development-step-22-etsy-repurpose-studio`
- Qualified implementation HEAD: `b0eded8`
- Delivery HEAD: the commit containing this report; the owner handoff records its exact SHA
- Push, merge, rebase, tag, or release: not performed

## Executive result

Step 22 adds a local-first, project-scoped Repurpose Studio without changing the
canonical `Project -> Research -> Write -> Review -> Produce -> Render -> Deliver`
workflow. A user can analyze current approved evidence, inspect reusable knowledge,
choose an explainable product recommendation, edit and design a product, prepare an
offline Etsy listing draft, validate and approve an immutable revision, render customer
files, download an immutable ZIP, and combine exact exported revisions in a bundle.

The implementation is a general `repurpose` domain. Etsy is the first versioned
marketplace profile, not the domain name. No live marketplace connection or publishing
claim is made.

## Source and Git safety

The Step 21 local branch and its origin-tracking reference both resolved to
`221957f3ca86cf44a94755641d11a6c4f1d86455`. The source commit is committed and belongs
to the expected history. The work was completed in a separate Step 22 worktree and
branch. The protected untracked Step 21 baseline was not modified.

`git fetch origin --prune` was attempted twice, including outside the filesystem
sandbox. Git reached GitHub but could not authenticate the configured remote, so the
remote was not refreshed. This is an environment credential limitation, not a silent
assumption that fetch succeeded.

## Architecture

| Layer | Responsibility |
| --- | --- |
| `core.domain.repurpose` | Strict value objects, recipes, design tokens, marketplace profile, revisions, validation contracts |
| `core.application.repurpose` | Extraction, recommendations, builders, product commands, validation, rendering, export and bundles |
| `core.infrastructure.storage.repurpose_store` | Project-scoped immutable records, atomic pointers, containment and long-path-safe publication |
| `ui.backend.workspace_api` | Thin same-origin HTTP command adapter and immutable ZIP streaming |
| `ui.frontend.repurpose.js` | Guided editor, progress, preview and job presentation; no product source-of-truth |

The application command service is the canonical entry point for UI and future adapters.
Long-running render and export operations reuse the existing persistent job system.
Preview data is bounded and rebuildable; full renders are backend-authoritative.

## Data model and source of truth

The knowledge catalog supports Fact, Event, Person, Place, Concept, and Question items.
Every item has a stable ID, type, language, origin hash, verification/review state, and
references to relevant sources, claims, scenes, script revisions, and visuals. The
extractor promotes only supported fact-check evidence to verified knowledge. Weak
deterministic entity/date candidates remain visibly reviewable; it does not present a
regex result as semantic certainty.

Protected source-of-truth includes:

- knowledge revisions and review decisions;
- product records, immutable revisions, current and approved pointers;
- upstream artifact hashes and selected knowledge/visual revisions;
- manual product copy, design settings, listings, rights confirmations and approvals;
- collections, bundle bindings, export manifests and checksums.

Rebuildable data includes preview thumbnails, bounded preview pages, render caches and
temporary ZIP staging. Browser local storage holds only the separate first-use guide
progress (`toyougen.repurposeGuide.v1`). Product state never depends on local storage.

Repurpose data is additive and self-versioned under the managed project output root.
No destructive Step 21 data migration is needed. Existing backup/restore traversal
preserves project source-of-truth and selected immutable exports.

## Recipes, designs and recommendations

The versioned recipe registry contains:

| Tier/family | Recipes qualified in Step 22 |
| --- | --- |
| Tier 1 / Card | Fact Card Set, Timeline Card Set |
| Tier 1 / Poster | Timeline Poster |
| Tier 1 / Document | Illustrated Mini Guide |
| Tier 1 / Activity | Quiz and Answer Key |
| Tier 2 | Person Card Set, One-page Reference, Study Guide, Matching Activity |
| Bundle | Learning Pack Bundle composed from exact product revisions |

The five tokenized design presets are Museum Archive, Vintage History, Minimal Modern,
Dark Documentary, and Kids Educational. Recommendations use versioned deterministic
minimum/recommended thresholds and display Strong, Good, Weak, or Unavailable with the
evidence counts that caused the result.

The fixture and browser journey exercised Fact Card Set, Quiz and Answer Key, and a
Learning Pack Bundle. Automated rendering tests additionally cover Timeline Poster,
Illustrated Mini Guide, the other recipe families, 36-card pagination, and a 20-page
guide. Recipe support is not inferred from file existence alone: signatures, dimensions,
page counts, manifests, checksums, validation and immutable revision binding are checked.

## Rendering, print and export

Pillow and fpdf2 were already locked dependencies and are reused. No new dependency was
added. Backend rendering records recipe/design/profile versions, source bindings, page
geometry and file hashes. It produces:

- A4 and US Letter PDFs;
- individual 300-DPI card PNGs;
- bounded PNG/JPG previews;
- explicit quiz answer keys;
- customer and listing packages;
- immutable bundle ZIPs with exact member bindings and a contents list.

Outputs are sRGB and intended for home printing. They are not described as CMYK or
professional press-ready. Effective print DPI is calculated from actual image pixels
and intended print area. Low resolution warns; incompatible rights, invalid signatures,
unsafe paths, stale bindings, overflow and missing required material block publication.

Each export directory is immutable. The customer ZIP excludes internal provenance and
managed paths; internal manifests remain separately available for audit. The UI exposes
a browser download link for every export history entry.

## Factual safety, rights and stale propagation

Product slots retain their knowledge ID and complete provenance when copy is shortened,
reordered, disabled, or paired with another approved visual. Unsupported factual edits
are fail-closed unless an explicit override acknowledgement is persisted on that exact
revision. Quiz answers are stored with their questions and cannot be generated as an
independent answer key.

Known-incompatible visual rights block export. Unknown manual rights require a persisted
confirmation for the selected visual revision. Actual decoded dimensions drive effective
DPI checks, and malformed, oversized or decompression-bomb images fail safely.

Stale state is derived after every read/restart by comparing immutable upstream bindings
with current artifact and visual evidence. A changed upstream revision makes only its
dependent Repurpose products Outdated. Video delivery remains independent. New render,
approval, export and bundle publication are blocked until rebuild/review, while all old
product revisions and exports remain byte-identical historical artifacts.

## UI and localization

The project navigation exposes a dedicated Repurpose workspace with Overview, Knowledge,
Products, Collections and Help. The editor uses Content, Design, Preview, Listing,
Validate and Export tabs. Basic controls are prominent; revision IDs, hashes, provenance
and print geometry use progressive disclosure. The user can inspect immutable history,
switch back to the current revision, replace visuals from the current project catalog,
confirm rights, and rebuild an Outdated draft from current knowledge.

Permanent UI strings have complete EN/RU key parity: 1,722 keys in each locale. Help
Center coverage includes the Studio, knowledge versus script, verification,
recommendations, every product family, bundles, DPI, rights, AI assistance, Etsy listing,
export, stale products and troubleshooting. The eight-step tutorial is resumable and
does not interfere with the First Video Guide.

## Acceptance journey

| # | User journey step | Result/evidence |
| ---: | --- | --- |
| 1 | Launch ToYouGen | PASS - loopback application served the fixture with defensive headers |
| 2 | Open an existing project | PASS - deterministic Napoleon/1812 fixture opened |
| 3 | Open Repurpose | PASS - dedicated project navigation entry |
| 4 | Analyze project | PASS - persisted analysis job completed |
| 5 | See truthful knowledge summary | PASS - 12 facts, 8 dated events, 8 questions, 2 reusable visuals |
| 6 | See recommendations | PASS - fit labels and evidence reasons shown |
| 7 | Create Fact Card product | PASS - recommended recipe created |
| 8 | Reorder/edit cards | PASS - order, title and copy persisted in a new revision |
| 9 | Replace one visual | PASS - `visual_gold` selected from the catalog and rights confirmed |
| 10 | Choose design | PASS - Vintage History selected and saved |
| 11 | Preview | PASS - bounded 960x1358 preview rendered |
| 12 | Validate | PASS - zero blockers; truthful offline Etsy-profile warning retained |
| 13 | Approve | PASS - exact validated revision approved |
| 14 | Create Etsy listing draft | PASS - deterministic draft edited and persisted |
| 15 | Export A4/Letter and cards | PASS - immutable ZIP downloaded through the browser |
| 16 | Create a second product | PASS - Quiz and Answer Key created, validated, approved and exported |
| 17 | Combine into bundle | PASS - collection selected two exact exported revisions |
| 18 | Export bundle | PASS - 28-file immutable bundle with two member bindings |
| 19 | Restart application | PASS - browser reload plus fresh service-instance persistence test |
| 20 | Reopen project | PASS - project and Repurpose state restored from disk |
| 21 | Confirm revisions/history | PASS - historical revision selector and three exports remained available |
| 22 | Change upstream artifact | PASS - fixture upstream binding was advanced |
| 23 | Confirm dependent product Outdated | PASS - products and bundle blocked; two stale blockers explained |
| 24 | Confirm historical export immutable | PASS - prior ZIP/manifests stayed present and unchanged |

The rebuild action was also exercised after reordering. It matched slots by knowledge
identity rather than display position, preserved manual override semantics, and returned
the new draft to zero blockers while retaining the original Outdated revision.

## Automated qualification

| Command/scope | Result |
| --- | --- |
| Full `pytest -q` repository suite | 798 passed, 5 skipped in 72.34 s |
| Repurpose domain/knowledge/security/scale/UI contract | 29 passed |
| Localization/workflow/UI/operator regression subset | 48 passed |
| Python ASCII and repository-language policy subset | 27 passed with related domain checks |
| Node syntax: `app.js`, `views.js`, `repurpose.js`, `help-content.js` | PASS |
| EN/RU key parity | PASS, 1,722 / 1,722 |
| `git diff --check` | PASS before final documentation commit |

Skipped tests are existing environment-conditional cases; no Step 22 failure was skipped.
The full suite includes Python compilation/import contracts, legacy Etsy compatibility,
backup/restore, storage, path/security, rendering and export regression coverage.

## Security and scale

The new tests cover traversal-like IDs and names, absolute paths, cross-project access,
invalid request shapes, optimistic revision conflicts, image signature and decoded-size
checks, decompression bombs, rights gates, local-path redaction, cache classification,
deep Windows render paths, backup/restore and immutable publication.

Representative scale qualification includes 500 knowledge items, paginated listing,
25 products within an 8-second test budget, 36 cards, and a 20-page guide. Preview and
catalog responses use bounded records rather than embedding every full-resolution asset.
The browser console had no errors or warnings during the final journey.

## Browser visual QA

Browsers were exercised through the actual local UI at 1280x720 and 390x844. Checks
included long Russian titles, navigation, empty/form error states, preview scaling,
buttons, visible keyboard focus, tutorial resume, English switching, Outdated status,
validation blockers and horizontal overflow. Final computed global overflow was zero for
the main Repurpose surfaces.

Evidence:

- [Desktop product preview](evidence/desktop-product-preview.png)
- [Desktop rebuilt validation](evidence/desktop-rebuild-validation.png)
- [Mobile overview at 390x844](evidence/mobile-overview-390x844.png)
- [Mobile Outdated product at 390x844](evidence/mobile-stale-product-390x844.png)

Findings discovered and fixed during visual/end-to-end QA:

1. Desktop product editor grid could widen the entire page; constrained grid items and
   wrapping now preserve the page viewport.
2. Deep product/render identifiers could exceed legacy Windows path handling; compact
   IDs and extended Win32 paths now protect contained managed locations.
3. Rebuilding an Outdated reordered product matched by slot position; it now matches by
   stable knowledge identity and has a regression test.

## Observability and jobs

Analyze, render, preview and export operations go through the existing persistent job
store and expose queued/running/completed/failed/cancelled states. The UI localizes both
operation and stage labels. Structured events identify project/product/revision and
stage but do not log full private source text, secrets, API keys, raw provider payloads,
or customer file paths.

## Legacy Etsy compatibility

The historical `core/production/products/etsy/generate_markdown.py` and
`generate_pdf.py` implementations and their CLI selection paths remain unchanged. They
are explicitly treated as legacy document exports. Repurpose Studio does not delete,
silently redirect, or change `--product etsy` / `--product all` behavior.

## Deterministic and optional-AI boundaries

Knowledge inventory for supported artifacts, recommendations, default product copy,
listing templates, validation, rendering, manifests, hashing, exports and bundle
composition are deterministic and work offline. Step 22 does not call a paid provider.
Future AI-assisted extraction or listing copy must reuse the existing provider consent,
cost, secret, version and persisted-request/response contracts; no such assistance is
claimed as currently qualified.

## Known limitations and manual verification

- Etsy rules are a versioned offline profile, not live marketplace policy. A seller must
  review the current marketplace rules before publishing.
- There is no Etsy login, direct publishing, competitor scraping, analytics, orders,
  fulfillment or marketplace-account automation.
- Output is sRGB/home-print oriented, not CMYK press-ready.
- Rights confirmation records the user's decision; it is not automated legal advice.
- No automatic translation is claimed when product language differs from source.
- The UI is a constrained template editor, not a freeform design canvas or GIS tool.
- Visual and factual quality still require a responsible final human review before sale.
- Remote provider-assisted semantic extraction/listing generation is an extension point,
  not an enabled Step 22 capability.

## Logical commits through qualification

| SHA | Commit |
| --- | --- |
| `ce360bb` | `docs(repurpose): define Step 22 architecture and product contracts` |
| `2e662cb` | `feat(repurpose): add versioned product domain and rendering` |
| `34b4cc9` | `test(repurpose): cover immutable render and export flow` |
| `538e3dd` | `feat(repurpose): expose command and local API workflow` |
| `494d449` | `feat(ui): add local-first Repurpose Studio` |
| `5b7418c` | `fix(repurpose): harden rendering and stale rebuilds` |
| `1556e01` | `feat(repurpose): polish studio guidance and exports` |
| `66b91d0` | `test(repurpose): qualify knowledge security and scale workflows` |
| `b0eded8` | `fix(repurpose): satisfy source language policy` |

## Recommended next work

Owner review should validate real customer copy and print a sample on intended printers.
After that, the most useful next milestone is a deliberately scoped provider-assisted
copy workflow or another marketplace profile, reusing the existing product and export
contracts. Direct marketplace publishing should remain a separate security and policy
milestone.
