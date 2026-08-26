# ToYouGen Step 24 Baseline Audit

Date: 2026-08-27

Target: Digital Product Engine 2.0 / Repurpose Studio 2.0

Decision at baseline: **Ready for implementation on the qualified Step 23 history**

## Source-control safety

- Repository: `C:\Users\QBIT PC\.codex\worktrees\2a45\ToYouGen`
- Qualified source branch: `Development-step-23-repurpose-quality-ux-hardening`
- Qualified source commit: `0aeef1ebbd7445d1caa514149eff995b49611908`
- Step 24 branch: `Development-step-24-digital-product-engine-2.0`
- The Step 24 branch was created directly from the qualified Step 23 commit.
- The worktree was clean before the branch was created.
- No existing Step 24 branch or worktree was reused.
- The configured remote is `origin` at `https://github.com/RevEtern1ty/ToYouGen.git`.
- A remote refresh was attempted before implementation. It could not complete because the external GitHub authentication/transport did not return. The operation was cancelled without changing repository history. Remote branch state is therefore unverified.
- No push, merge, tag, rebase, destructive reset, or shared-history rewrite was performed.
- Local Step 22 and Step 23 branches are preserved. Their commits are ancestors of Step 24, so the new branch retains all qualified local work that has not been published to GitHub.

## Executable baseline

The complete test suite was run from the Step 24 branch before source changes:

```text
813 passed, 5 skipped, 1 warning in 79.55s
```

The warning was a Windows ACL-related `pytest` cache write warning and did not affect test execution. Dependencies were installed in the ignored local directory `.runtime-step24-deps`; no dependency directory or test scratch directory is intended for version control.

## Existing architecture

The Step 23 implementation is a working local-first foundation rather than a scaffold:

- `core/domain/repurpose/models.py` owns strict dataclass serialization for knowledge catalogs, product content, design configuration, immutable product revisions, mutable product pointers, validation reports, and collection presets.
- `core/domain/repurpose/recipes.py` owns a recipe registry, design-template registry, and the Etsy local marketplace profile.
- `core/application/repurpose/knowledge_extractor.py` and `knowledge_service.py` build and review source-linked knowledge.
- `core/application/repurpose/builder_service.py` snapshots selected knowledge into product content and listing drafts.
- `core/application/repurpose/product_service.py` creates immutable revisions, duplicates products, builds bundles, and computes selective stale state from upstream bindings.
- `core/application/repurpose/rendering_service.py` is the authoritative Pillow/fpdf2 preview and final renderer. Preview and final pages already share the same page-rendering path.
- `core/application/repurpose/validation_service.py` gates content, provenance, rights, image resolution, layout, listing, render, and bundle state.
- `core/application/repurpose/export_service.py` requires an exact current approved revision and builds separated customer, listing, preview, and internal artifacts. Customer archives exclude internal artifacts.
- `core/infrastructure/storage/repurpose_store.py` persists catalogs, products, immutable revisions, validations, collections, renders, and exports beneath the existing project/output roots using guarded identifiers and atomic JSON writes.
- `core/application/repurpose/command_service.py`, `ui/backend/repurpose_handler.py`, and `ui/backend/workspace_api.py` provide the application boundary and thin HTTP routing.
- `ui/frontend/repurpose.js` provides Overview, Knowledge, Products, Collections, and Help surfaces plus product editing for Content, Design, Preview, Listing, Validate, and Export.
- Existing backup, recovery, support-diagnostic, path-safety, cross-project access, archive privacy, pagination, restart, and stale-state coverage includes Repurpose Studio data.

## Persisted schema baseline

- Current persisted Repurpose schema version: `1`.
- Current knowledge types: `Fact`, `Event`, `Person`, `Place`, `Concept`, and `Question`.
- Knowledge items already retain stable identifiers, language, origin, source/claim/scene/script references, evidence, approval, visual references, timestamps, an origin hash, stale state, optional answer/date label, and metadata.
- Knowledge catalogs and product revisions are immutable revisions with content hashes and upstream bindings.
- Product records retain current and approved revision pointers and export history.
- The current collection preset is useful for defaults, but it is not yet the Step 24 Product Line/Series aggregate.
- The existing marketplace contract is coupled to a single Etsy local profile and must be generalized without breaking its v1 behavior.

## Verified Step 23 capabilities to preserve

- Immutable product revision history and restart-safe persistence.
- Exact-revision approval and export gates.
- Selective stale behavior when unrelated knowledge changes.
- Edited product copy that does not mutate the knowledge catalog.
- Truthful page counts, page navigation, dimensions, DPI checks, and overflow guards.
- Answer-key generation and exact bundle member binding.
- Rights review and real image-header validation.
- Safe filenames, Windows path bounds, ZIP hygiene, cross-project isolation, and support-bundle privacy.
- Pagination and the existing 500-knowledge-item / 25-product scale qualification.
- Responsive and localized Repurpose UI contracts from Step 23.

## Step 24 gaps found

The audit confirms that the following are implementation gaps, not documentation-only tasks:

1. Expand Knowledge 2.0 to every required semantic type and add typed relations, revision/current semantics, rights, and product-usage dependencies.
2. Replace broad recommendation categories with a deterministic scored Product Opportunity Engine that exposes status, reason codes, explanations, missing inputs, blockers, and applied defaults.
3. Formalize Product Family -> Recipe -> Master Product -> immutable Product Revision -> Variant, including variant identity, product-specific overrides, audiences, and series membership.
4. Fully qualify the five flagship product families: card set, timeline poster, illustrated mini guide, quiz plus worksheet pack, and exact-revision learning bundle.
5. Introduce a shared composition model, layout families, six Step 24 themes, effective design snapshots, and explicit preview/final composition parity.
6. Add unified editorial, factual/provenance, visual, rights, layout, print, buyer, listing, and marketplace health with blocker precedence and Draft/Production/Premium modes.
7. Generalize marketplace handling behind adapters while preserving the Etsy local v1 profile and centralized package constraints.
8. Derive Buyer Experience and deterministic listing/mockup artifacts exclusively from actual rendered/exported content.
9. Add explicit Product Line/Series persistence, cross-product dependency edges, variants, and selective stale traversal.
10. Upgrade the product workspace to Content, Design, Preview, Listing, Publish, and Export with Quick -> Customize -> Advanced disclosure, relevant controls, Auto Compose, and explicit dirty/save safety.
11. Add deterministic migration from schema v1 and prove preservation of approvals, exports, listings, rights, historical revisions, and restart behavior.
12. Requalify failure cases, the required scale matrix, desktop/mobile browser workflows, real rendered artifacts, package contents, interruption safety, and complete regression.

## Implementation policy

- Changes will be delivered in small logical commits whose messages and content are in English.
- Existing Step 22/23 contracts remain backward compatible unless a verified migration explicitly replaces them.
- The representative Step 24 fixture will be isolated and deterministic; real user projects, including the Napoleon project, will not be mutated.
- No live Etsy integration, hosted SaaS, mandatory AI dependency, Canva clone, or other excluded feature will be introduced.
- Qualification is not complete until the five flagship products are rendered, validated, exported, visually inspected, restart-tested, and exercised through desktop and mobile browser flows.
