# Step 23 Repurpose Studio UX Findings

Audit date: 2026-08-22

This log records findings from browser dogfooding with deterministic healthy,
partial, research-heavy, old, stale, messy, and minimal projects. Status is
updated only after a browser or artifact regression check.

Disposition: 22 findings (P1: 8 fixed; P2: 13 fixed, 1 deferred). The deferred
archive action is documented in the final report; no destructive delete was added.

| ID | Severity | Scenario | Observed | Expected | Evidence | Planned regression | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UX-001 | P1 | Edit a product title, then open Design and return to Content | The edit disappears while the global header continues to say Saved | Manual-save forms must show Unsaved and guard any navigation that discards values | Browser dogfood, healthy fixture | Browser form dirty/guard test | Fixed |
| UX-002 | P1 | Use the Russian interface | Recipe descriptions, fit reasons, validation messages, and remediation remain English | All user-facing Step 23 copy is localized; opaque IDs remain in details | Browser snapshots, healthy fixture | RU/EN DOM contract and browser checks | Fixed |
| UX-003 | P1 | Open Products rather than Overview | Every non-bundle recipe has an enabled Create button, including recipes that do not meet current prerequisites | The same deterministic fit gate and missing-input explanation must apply everywhere | Browser and source inspection | UI gate plus backend minimum test | Fixed |
| UX-004 | P1 | Work with 500 knowledge items | The client requests all 500 items and offers no search, filters, pagination, or duplicate signal | Bounded pages, search, type/review filters, result counts, and duplicate warnings | Source inspection; scale fixture | 500-item service/UI test | Fixed |
| UX-005 | P1 | Add an event or question manually | The form has no event date or question answer input, so it can create unusable recipe inputs | Required type-specific fields are collected and validated | Browser/source inspection | Manual event/question validation test | Fixed |
| UX-006 | P1 | Review a product with image blockers | Repeated blockers are indistinguishable and offer no slot/action target | Each issue identifies its target and links to the relevant editor surface | Browser validation run | Localized actionable validation DOM test | Fixed |
| UX-007 | P2 | Inspect a historical product revision | Inputs look editable, but Save is absent | Historical revisions are visibly read-only and all controls are disabled | Source/browser inspection | Historical read-only DOM test | Fixed |
| UX-008 | P2 | Choose a design preset | Presets are technical select options with no swatch or explanation; some exposed controls do not affect output | Presets have visual identity and every exposed control truthfully affects render output | Browser/source/artifact inspection | Preset rendering comparison | Fixed |
| UX-009 | P2 | Preview a multi-page product | Only page 1 is available and format labels are raw enum values | Page count, previous/next navigation, friendly format labels, and overflow state are visible | Browser preview run | Multi-page preview test | Fixed |
| UX-010 | P2 | Approve a passing revision | The status changes to Approved, but the validation panel still says Ready to approve | The health summary must reflect validation, approval, staleness, and export state consistently | Browser dogfood | Approval-state DOM test | Fixed |
| UX-011 | P2 | Inspect an export | History shows export/revision IDs only; buyer contents, size, compatibility, and seller/buyer archive distinction are absent | Human-readable export summary with explicit buyer ZIP and marketplace package | Browser and ZIP inspection | Export summary and archive contract test | Fixed |
| UX-012 | P2 | Create and use a collection | Collection defaults are not selectable while creating a product and raw template/profile IDs dominate the card | Collections must actually apply reusable design, footer, and output defaults | Browser/source inspection | Collection application test | Fixed |
| UX-013 | P2 | Choose a visual in a slot | The picker lists revision IDs without thumbnail, source, aspect, rights, or crop context | The current visual is recognizable and its print/crop state is visible before validation | Browser dogfood | Visual picker DOM test | Fixed |
| UX-014 | P2 | First-time Repurpose tour | The tour has four generic steps and does not cover review, preview, validation, approval, export, or stale rebuild | A resumable end-to-end tour covers the real release path | Source inspection | Tutorial contract test | Fixed |
| UX-015 | P2 | Edit listing metadata | No counters, duplicate-tag feedback, or full contents/printing/usage editing are provided | Marketplace fields expose profile limits and all exported listing copy | Browser/source inspection | Listing counter/field test | Fixed |
| UX-016 | P2 | Navigate the product editor | Recipe and revision IDs are primary content and tabs overflow horizontally in a narrow column | Primary surfaces use human labels; technical identity is progressive disclosure | Desktop screenshot | Desktop/mobile screenshot comparison | Fixed |
| UX-017 | P1 | Switch between projects after using filters/editor state | Repurpose catalog, filters, and selected product can survive the project change | Project-scoped state must reset atomically on topic change | Browser cross-project dogfood | Topic-switch UI contract | Fixed |
| UX-018 | P2 | Open the editor at 390–768 px with 25 products | The long library precedes the editor and field grids create horizontal overflow | Selected work appears first and every Repurpose surface fits narrow viewports | 390/768 screenshots | Responsive CSS contract and browser matrix | Fixed |
| UX-019 | P2 | Download Russian products and bundles | Generic archive names and ASCII-collapsed member folders are ambiguous | Customer-visible names are portable, descriptive, and collision-free | HTTP headers and extracted bundle | Filename/archive inventory test | Fixed |
| UX-020 | P1 | Confirm discard, then let the requested action fail | Dirty state is cleared before the action succeeds | Failed actions retain the unsaved warning and visible form values | Source audit after failure injection | Dirty-state ordering contract | Fixed |
| UX-021 | P2 | Remove an obsolete unexported product | No archive action exists | Prefer guarded archive without deleting historical exports | Architecture audit | Not implemented; no unsafe delete added | Deferred |
| UX-022 | P2 | Recover from an accidental generated-copy edit | Revision history exists but no lightweight restore action is present in the slot editor | Restore deterministic source copy without a generic undo framework | Browser/source audit | Restore-generated-text UI contract | Fixed |
