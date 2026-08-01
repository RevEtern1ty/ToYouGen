# Production Quality Build Handoff

Updated: 2026-08-01
Working branch: `Development-step-20-production-quality`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`

## Current Phase

Phase 2 - Reliability is complete. The implementation commits are:

1. `f11bbb7` - native Windows long-path publication, compact quality-report
   storage with legacy reads, classified retention, streaming upload ingest,
   free-space preflight, and isolated backup rehearsal.
2. `e87ab17` - shared resource-bounded scheduler, workspace backpressure and
   state, unified FFmpeg/ffprobe discovery, Doctor integration, and reliability
   regression coverage.
3. `c80b5c6` - render-plan and export enforcement of
   `video.max_duration_sec`.

The next required work is Phase 3 - Canonical pipeline:

1. IMP-003: make the browser application graph canonical and make CLI/API thin
   adapters over the same versioned application commands.
2. IMP-024: verify Tk dynamic use and browser parity, then add an evidence-based
   deprecation path without speculative removal.
3. IMP-025: classify every dead-code/stub candidate after static and dynamic
   inspection; remove only candidates with a tested replacement.

Do not start Phase 4 until CLI/API deterministic fixture equivalence, legacy
compatibility behavior, browser parity, and the complete offline suite pass.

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

Continue autonomously from Phase 3 using the imported audit and issue matrix.
First inventory every production entry point and build one deterministic fixture
that can run through CLI and API over the same application commands. Preserve
legacy names with explicit deprecation behavior. Inspect Tk and zero-static-use
candidates dynamically before classifying or removing anything. Commit adapters,
compatibility/deprecation work, and proven removals separately; run phase-specific
equivalence tests and the complete offline suite before continuing to Phase 4.
