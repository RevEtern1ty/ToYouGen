# Production Quality Build Handoff

Updated: 2026-08-01
Working branch: `Development-step-20-production-quality`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`

## Current Phase

Phase 0 - Baseline and branch creation is complete. The gate is the baseline documentation commit containing this file. Product behavior has not changed in this phase.

The next required work is Phase 1 - Accuracy:

1. IMP-001: replace overlap-based fact support with multilingual, claim-aware evidence matching and explicit uncertainty.
2. IMP-002: make export fail closed unless the exact current script revision has a fresh passing content-quality report.
3. IMP-018: make locale-sensitive quality analysis explicit and test supported and unsupported locales.

Do not start Phase 2 until all Phase 1 issue-level acceptance tests and the complete offline test suite pass.

## Baseline Evidence

- Short-path offline suite: `563 passed, 5 skipped`.
- Calibrated long-path suite: `3 failed, 560 passed, 5 skipped`; all three failures reached deep quality-report paths and failed during atomic replacement.
- Real FFmpeg targeted suite: `12 passed` using the bundled FFmpeg and ffprobe binaries.
- Browser inspection found truthful blocked state inside Render, but false generated/approved summary states for an empty project.
- Browser inspection found mobile overflow and undersized controls at 390x844.
- The verified first-video export had `116/116` manifest hashes and a valid MP4, but its passing fact-quality result does not prove semantic factual support.
- No paid provider smoke-test opt-in variables were enabled and no paid provider call was made.
- Existing stashes were inspected read-only and were not modified.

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

Continue autonomously from Phase 1 using the imported audit and issue matrix. First inspect the fact-check, content-quality, export-gate, locale-analysis implementations and their tests. Implement only Phase 1 changes, add adversarial multilingual and stale/missing-report regressions, run targeted tests and the full offline suite, update the issue matrix and this handoff, then commit the phase as one or more clean logical commits. Continue through the later phases only after the Phase 1 gate passes.
