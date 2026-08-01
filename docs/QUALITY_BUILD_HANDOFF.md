# Production Quality Build Handoff

Updated: 2026-08-01
Working branch: `Development-step-20-production-quality`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`

## Current Phase

Phase 3 - Canonical pipeline is complete. The implementation commits are:

1. `7ad79c3` - schema-versioned production commands shared by CLI/HTTP,
   production handler extraction, canonical snapshot route, and immutable
   effective project/render specs in jobs, plans, manifests, and UI responses.
2. `d1dd756` - explicit legacy mock-media and Tk deprecation notices with a
   not-before 2026-12-01 / 1.2.0 removal window.
3. `99c0407` - separate removal of three candidates proven unused by static and
   dynamic inspection, with retained registry/compatibility candidates tested.

The next required work is Phase 4 - UX truth:

1. IMP-005: derive every stage state from a versioned backend workflow state
   machine; remove false generated/approved frontend derivation.
2. IMP-010: make the browser usable at 390x844 and enforce 44x44 primary targets,
   keyboard flow, focus visibility, accessible names, and non-color status.
3. IMP-016: replace one-second idle/hidden polling with visibility-aware
   backoff or a simpler event mechanism.
4. IMP-021: guide uninitialized and migration-required first run safely.
5. IMP-023: replace 15 flat technical tabs with seven progressive workflow
   stages while preserving advanced access and compatibility mapping.

Do not start Phase 5 until empty/partial/stale/error state fixtures, responsive
viewport checks, keyboard/accessibility checks, polling budgets, first-run
migration flows, and the complete offline suite pass.

## Baseline Evidence

- Short-path offline suite: `563 passed, 5 skipped`.
- Calibrated long-path suite: `3 failed, 560 passed, 5 skipped`; all three failures reached deep quality-report paths and failed during atomic replacement.
- Real FFmpeg targeted suite: `12 passed` using the bundled FFmpeg and ffprobe binaries.
- Browser inspection found truthful blocked state inside Render, but false generated/approved summary states for an empty project.
- Browser inspection found mobile overflow and undersized controls at 390x844.
- The verified first-video export had `116/116` manifest hashes and a valid MP4, but its passing fact-quality result does not prove semantic factual support.
- No paid provider smoke-test opt-in variables were enabled and no paid provider call was made.
- Existing stashes were inspected read-only and were not modified.

## Phase 1 Evidence

- Full offline suite: `618 passed, 5 skipped` in 30.42 seconds; 623 collected.
- Multilingual fact safety: `32 passed`, including 24 unsafe adversarial and six
  exact-span supported fixtures plus extraction coverage cases.
- Locale quality rules: `10 passed`.
- Export readiness and override contract: `13 passed`.
- Artifact completeness: `14 passed`.
- Complete browser backend workflow: `1 passed` with premature export rejected
  as HTTP 409 and the accepted warning override persisted in the manifest.
- Python source/fixture ASCII policy regression: `43 passed` across the policy,
  adversarial fact, and locale suites.
- No paid provider request was sent.
- Read-only reanalysis of the first-video script: 1,030 words, 91 sentences,
  five extracted claims, zero supported, zero contradicted, five insufficient,
  suspicious extraction, and blocked content quality. The old schema-1 fact
  report is incompatible with the new gate.
- Safety and migration behavior are documented in
  `docs/FACTUAL_AND_EXPORT_SAFETY.md`.

## Phase 2 Evidence

- Implementation commits: `f11bbb7`, `e87ab17`, and `c80b5c6`.
- Atomic short-path regression: 10 passed.
- The three calibrated long-root failures from the baseline now pass.
- Streaming upload disconnect, exact-length, rolling-hash, atomic-publication,
  duplicate, and cleanup contracts pass.
- Storage preview/confirmation, protected-file recheck, pin, audit,
  free-space-preflight, and isolated backup-rehearsal contracts pass.
- Scheduler capacity, queue overflow, resource pools, cancellation, and
  single-render behavior pass.
- Real FFmpeg suite: 12 passed through the central resolver without explicit
  environment paths.
- Full normal-path suite: `627 passed, 3 skipped`.
- Full calibrated long-path suite: `627 passed, 3 skipped` in 42.02 seconds.
  The single warning came from pytest's own cache directory, not a product path.
- Python compile and JavaScript syntax checks pass.
- No paid provider request was sent.
- Reliability, migration, API, and operator contracts are documented in
  `docs/QUALITY_BUILD_RELIABILITY.md`.

## Phase 3 Evidence

- Implementation commits: `7ad79c3`, `d1dd756`, and `99c0407`.
- CLI and HTTP deterministic production snapshots are identical.
- CLI and HTTP export adapters preserve identical manifest data.
- Generation jobs persist the effective project spec; render plans and manifests
  persist validated project/render spec hashes; UI snapshots expose the same.
- Canonical dependency tests prohibit imports from `core.pipeline` and Tk.
- Production actions are extracted from `WorkspaceApi._execute` into a feature
  handler and versioned command service.
- Legacy mock-media and Tk surfaces remain compatible but print bounded,
  actionable deprecation notices.
- Three unused candidates were removed separately; dynamically registered and
  compatibility candidates remain protected by tests.
- Targeted canonical/impacted suite: `107 passed`.
- Full offline suite: `635 passed, 3 skipped` in 38.85 seconds.
- No paid provider request was sent.
- Architecture, migration, deprecation, and dynamic-use evidence are documented
  in `docs/CANONICAL_PRODUCTION_PIPELINE.md`.

Full commands, environment data, storage measurements, and browser measurements are in `docs/QUALITY_BUILD_BASELINE.md`. The issue contract is in `docs/QUALITY_BUILD_ISSUE_MATRIX.md`.

## Repository State Contract

- Preserve the exact target branch name.
- Preserve the imported audit PDF and the prior audit report artifacts as baseline evidence.
- Do not push, merge, tag, release, upload, or publish.
- Do not invoke paid providers without explicit user authorization.
- Stage named files only; never use `git add .` or `git add -A`.
- Keep permanent repository content in English except explicitly allowed localization and user-facing audit/report artifacts.
- After every logical commit, run `git status --short`, `git diff --check`, and inspect `git show --stat --oneline HEAD`.
- Update this file at each clean phase boundary with the completed gate and the exact next phase.

## Continuation Prompt

Continue autonomously from Phase 4 using the imported audit and issue matrix.
Start with a backend stage-state contract derived from artifacts, approvals,
freshness, blockers, active jobs, and failures, then make the frontend render it
without inventing state. Introduce the seven-stage compatibility map before
changing navigation. Add visibility-aware polling, guided first-run migration,
responsive 390/768/1280/1920 checks, keyboard/accessibility contracts, and
browser screenshots. Preserve advanced routes and do not claim human usability
evidence without real participants. Run the complete offline suite before Phase 5.
