# Repurpose Studio

Repurpose Studio turns reviewed ToYouGen project material into reusable digital-product
revisions. It is an optional project workspace and does not add a gate to the canonical
video workflow.

## Architecture map

The Step 21 inputs used by the studio are:

| Input | Existing authority | Repurpose use |
| --- | --- | --- |
| Project metadata | topic registry and project data | title and product language defaults |
| Sources | `SourceService` and source store | source identity and provenance |
| Text | approved artifact revision pointers | immutable upstream bindings |
| Fact checking | version-bound quality reports | verified fact candidates and evidence |
| Editorial quality | quality report store | review context, not invented confidence |
| Scenes and scripts | workspace DTOs and approvals | scene and narrative references |
| Visuals | `VisualWorkflowService` and `VisualStore` | approved reusable revisions and rights metadata |
| Jobs | persistent generation job store and scheduler | render/export lifecycle |
| Runtime paths | operator settings and path policy | containment, long paths, and isolation |
| Backup/storage | existing project/output/export traversal | preservation and cleanup protection |

The command flow is:

`HTTP/UI -> Repurpose command adapter -> application service -> domain service -> store/renderer`

HTTP handlers validate transport shape and invoke application commands. Product rules,
stale checks, rights gates, and export decisions are not implemented in routes or
browser code.

## Workspace flow

1. Analyze the project.
2. Review or search the paged knowledge inventory and its provenance.
3. Choose an available recommendation with localized, explicit reasons.
4. Create and edit a product revision, optionally applying a collection preset.
5. Select a design preset and print profile.
6. Render and page through the bounded preview.
7. Edit the deterministic Etsy listing draft.
8. Follow actionable validation issues, then approve the exact current revision.
9. Create an immutable export and choose either the customer or marketplace download.
10. Combine approved current product revisions into a bundle when useful.

The UI hides managed paths. Advanced provenance and render details remain inspectable.
Product forms use explicit Save with an unsaved-state marker and navigation guard;
there is no silent Repurpose autosave. Historical revisions are read-only.

Support bundles include bounded Repurpose product, validation, render, export, and job
metadata. Product copy, source text, secrets, and local paths are deliberately excluded.

## Product families and current recipes

Tier 1 recipes are Fact Card Set, Timeline Card Set, Timeline Poster, Illustrated Mini
Guide, and Quiz with Answer Key. They reuse four builders: card, poster, document, and
activity. A Learning Pack is a bundle of existing approved product revisions, not a
fifth content generator.

Recipes are versioned declarations. Adding a marketplace or recipe must not require a
new editor architecture.

Step 24 publishes version-2 flagship recipes, controlled product variants, product
lines, explainable opportunity scoring, shared composition snapshots, nine-area Product
Health, and listing mockups derived from real rendered pages. Version-1 recipes remain
loadable for historical products. See [Digital Product Engine 2.0](REPURPOSE_ENGINE_2.md)
for the current architecture and operational contract.

## No-provider operation

The complete core workflow is deterministic and local. AI is not required to analyze
supported facts, create default product copy, generate listing templates, render files,
or export packages. Provider assistance may later improve copy only after explicit
consent; it may never silently replace manual edits.

## Operational boundaries

Repurpose Studio does not publish to Etsy, require Etsy credentials, scrape listings,
judge copyright, or claim knowledge of live marketplace ranking. The Etsy profile is
an offline versioned validation profile.

See also:

- [Product model](REPURPOSE_PRODUCT_MODEL.md)
- [Rendering](REPURPOSE_RENDERING.md)
- [Export](REPURPOSE_EXPORT.md)
- [User guide](REPURPOSE_USER_GUIDE.md)
- [Digital Product Engine 2.0](REPURPOSE_ENGINE_2.md)
- [Step 24 architecture decision](ADR-003-DIGITAL-PRODUCT-ENGINE-2.md)
