# Repurpose Product Model

## Knowledge catalog

A catalog revision contains stable knowledge items. Step 24 supports `fact`, `event`,
`person`, `place`, `concept`, `question`, `cause_effect`, `comparison`, `statistic`,
`definition`, `relationship`, `period`, `claim`, `visual_candidate`, and
`learning_objective`. Each item records:

- stable ID and origin hash;
- title, body, short body, and language;
- source, claim, scene, script-revision, and visual references;
- verification and review status;
- deterministic, provider-assisted, generated, manual, or imported origin;
- created and updated timestamps;
- stale evidence derived from exact upstream bindings.

Supported fact-check results are eligible for factual products. Heuristic candidates
are never described as verified. User review decisions survive re-analysis when the
origin hash still matches.

## Recipe

A recipe is an immutable versioned declaration with a family, requirements, content
slot schema, supported layouts and formats, default design, and validation rule IDs.
Recipe identity is stored as `recipe_id` plus `recipe_version`; a new contract requires
a new version.

## Product record and revision

A product record contains stable identity and pointers:

- product ID and recipe identity;
- title and family;
- current revision ID;
- approved revision ID, if any;
- revision history summary;
- created and updated timestamps;
- collection ID, if any;
- last immutable export reference.

Every saved revision is immutable and contains selected knowledge IDs, product copy,
visual revision IDs, design tokens, output profiles, listing fields, origin metadata,
rights confirmations, exact upstream bindings, and validation evidence. Updates use an
expected-current-revision compare-and-swap contract to reject stale editor writes.

## Status derivation

Status is backend-derived:

- `draft`: editable current revision;
- `needs_review`: factual or rights review remains;
- `approved`: current revision is the approved revision;
- `outdated`: an upstream binding no longer matches;
- `ready_to_export`: current approved revision passes current validation;
- `exported`: current approved revision has an immutable export;
- `blocked`: validation has one or more integrity or safety blockers.

An existing export never changes status or content. A new export is blocked when the
current product revision is stale.

## Listings and origin

Listing content belongs to the product revision. Deterministic defaults come only from
the manifest. Manual edits are marked `human_edited`. Future provider-assisted edits
must record provider/model/version metadata without exposing provider requests, secrets,
or private source text to customer files.

## Collections and bundles

A collection preset stores a default design, footer, output profiles, and listing tone.
A bundle revision stores exact member product revision IDs. If any member is stale,
unapproved, or no longer current, a new bundle export is blocked. Existing bundle
exports remain immutable.

## Engine 2.0 sidecar

`state.v2.json` adds typed node lifecycle, relations, dependency edges, master-bound
variants, and immutable product-line design snapshots without rewriting v1 records.
Variant overrides are keyed by knowledge ID and field, and cannot mutate catalog source
text. Composition and Product Health records are derived, versioned evidence. See
[ADR-003](ADR-003-DIGITAL-PRODUCT-ENGINE-2.md).
