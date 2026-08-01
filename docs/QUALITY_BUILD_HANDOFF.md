# Production Quality Build Handoff

Updated: 2026-08-01
Working branch: `Development-step-20-production-quality`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`

## Current Phase

Phase 1 - Accuracy is complete. The implementation commits are:

1. `e69afa1` - multilingual fact report schema 2, exact evidence spans,
   fail-closed verdicts, suspicious extraction coverage, and locale-aware
   content-quality analyzer version 2.
2. `4af594a` - versioned export readiness, structured blockers, strict report
   freshness, warning-only human overrides, API/UI state, and manifest audit.

The next required work is Phase 2 - Reliability:

1. IMP-004: centralize safe Windows path budgeting and short atomic paths.
2. IMP-006: add classified storage inventory, retention preview, and protected
   cleanup.
3. IMP-007: replace whole-body media upload reads with bounded streaming ingest.
4. IMP-008: introduce a persisted, resource-bounded job scheduler.
5. IMP-013: enforce maximum video duration in the effective render and export
   specification.
6. IMP-014: centralize FFmpeg and ffprobe discovery and diagnostics.

Do not start Phase 3 until all Phase 2 issue-level acceptance tests and the
complete offline suite pass.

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

Continue autonomously from Phase 2 using the imported audit and issue matrix.
Start with a shared path-budget contract and calibrated long-root regressions,
then implement storage inventory/retention, bounded upload streaming, scheduler
budgets, duration enforcement, and unified FFmpeg discovery in coherent logical
commits. Preserve compatibility and real user data, run issue-specific tests and
the complete offline suite, update the issue matrix and this handoff, and only
then continue to Phase 3.
