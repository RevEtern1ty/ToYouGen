# ADR-003: Additive Digital Product Engine 2.0 sidecar

- Status: accepted for Step 24
- Date: 2026-08-27
- Source baseline: `Development-step-23-repurpose-quality-ux-hardening` at `0aeef1ebbd7445d1caa514149eff995b49611908`

## Context

Step 23 already stores immutable knowledge catalogs, product revisions, approval
pointers, validations, renders, listings, and exports. Step 24 needs richer knowledge
types and relations, variants, product lines, dependency edges, composition snapshots,
and product-health results. Rewriting historical v1 objects would invalidate hashes and
could reinterpret an already approved or exported product.

## Decision

Keep every v1 source object authoritative and add a typed, project-scoped sidecar at
`repurpose/v1/engine/state.v2.json`. On first access the engine deterministically
reconciles current v1 catalogs and products into v2 nodes and dependency edges.
Relations, variants, and product-line snapshots are stored only in the sidecar. Product
Health and composition documents are immutable derived records stored beside their
owning products.

The sidecar is additive:

- it never rewrites a knowledge catalog, product revision, approval, render, or export;
- every variant binds one exact master product revision;
- product-specific copy lives in typed overrides and never edits source knowledge;
- every product line stores an effective design snapshot and its hash;
- stale state is recalculated from exact knowledge-to-product dependency edges;
- corrupt v2 state fails explicitly instead of falling back to an empty state.

Preview and final output share `CompositionService`. A composition document contains the
chosen order, layout family, blocks, source IDs, theme, audience, density, language, and
page geometry. Its canonical hash participates in render identity, preventing browser
preview logic from drifting away from backend export composition.

Marketplace behavior is delegated to versioned offline adapters. `etsy-local-v1` keeps
its historical limits; `generic-local-v1` is a separate local packaging contract. No
adapter authenticates, publishes, scrapes, or claims knowledge of current marketplace
state.

## Migration and recovery

Migration is resumable because reconciliation derives the same nodes and dependency
identities from immutable source records. Atomic publication protects the sidecar and
derived records. A failed or interrupted write cannot replace the last complete state.
Old Step 22/23 projects require no destructive schema operation and remain readable by
the v1 services.

## Consequences

- Historical approvals and exports retain their original meaning and hashes.
- A changed knowledge item stales only products that consume it; historical packages
  remain immutable.
- New knowledge types and relations can be added without changing each product builder.
- Master products support multiple audience, print, theme, density, and marketplace
  variants without duplicating source knowledge. Language remains bound to the master;
  a translated language requires its own reviewed master product.
- The v2 sidecar is not a replacement for v1 product revisions. A future canonical v3
  format would require a separate ADR and explicit migration tooling.
