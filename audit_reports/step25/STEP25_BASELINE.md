# ToYouGen Step 25 Baseline

Date: 2026-08-27

Scope: full-project audit, hardening, regression, recovery, and production dogfood qualification.

## Source-control state

- Canonical worktree: `C:\Users\QBIT PC\.codex\worktrees\2a45\ToYouGen`
- Verified source branch: `Development-step-24-digital-product-engine-2.0`
- Verified source commit: `e2db9f9dd4fcf11bbeff0863d6f3ba5c86924c46`
- Step 25 branch: `Development-step-25-full-project-audit-hardening`
- The Step 25 branch was created directly from the verified Step 24 commit with a clean tracked worktree.
- Step 23 commit `0aeef1ebbd7445d1caa514149eff995b49611908` is an ancestor of the source commit.
- The Step 23-to-Step 24 range contains **11 commits**, not the 10 reported in the handoff. The history is preserved unchanged.
- Remote `origin` is `https://github.com/RevEtern1ty/ToYouGen.git`.
- Live remote inspection and publication were attempted non-destructively, but Git Credential Manager has no saved GitHub account and Git cannot authenticate. No remote state was changed; live remote divergence remains unverified.
- Existing local worktrees, detached worktrees, recovery branches, and backup branches were left untouched.
- No merge, rebase, reset, clean, force-push, tag, release, or history rewrite was performed.

## Executable baseline

The complete suite was run before any Step 25 source change:

```text
833 passed, 5 skipped, 1 warning in 124.11s
```

Command:

```powershell
$env:PYTHONPATH='.runtime-step24-deps;.'
python -m pytest -q -rs --basetemp .pytest-tmp-step25-baseline
```

The five skips were inspected:

1. `tests/test_audio_domain_provider.py:266` — paid ElevenLabs smoke test, explicitly opt-in.
2. `tests/test_openai_responses_provider.py:237` — paid OpenAI smoke test, explicitly opt-in.
3. `tests/test_real_ffmpeg_rendering.py:39` — real FFmpeg integration; both FFmpeg and ffprobe are absent from `PATH`.
4. `tests/test_real_ffmpeg_rendering.py:125` — second real FFmpeg integration scenario with the same unavailable-tool prerequisite.
5. `tests/test_visual_workflow.py:581` — local visual-provider smoke test, explicitly opt-in.

The paid-provider skips are appropriate because Step 25 does not authorize paid calls. The local-provider skip is environment-dependent and must not be represented as a qualified live provider. The FFmpeg skips are a material qualification limitation until the tool resolver and all configured/managed locations are also checked during the video audit.

## Baseline warning

Pytest reported one `PytestCacheWarning` while creating `.pytest_cache/v/cache/nodeids` on Windows (`WinError 183`). Test execution and result collection completed successfully. The warning is retained as an audit input because deterministic clean test runs and Windows filesystem behavior are in scope.

## Initial constraints

- Runtime dependencies are available only through the ignored local `.runtime-step24-deps` directory in this worktree.
- The host has Python 3.14.0.
- `ffmpeg.exe` and `ffprobe.exe` were not found on `PATH` at baseline.
- Ignored runtime state exists from earlier Step 22/24 qualification runs. It is preserved and will not be confused with the isolated Step 25 dogfood project.
- GitHub publication cannot be claimed unless credentials become available and a live remote comparison plus normal upstream push succeeds.

## Audit rule

No broad defect fix starts until the initial findings inventory is frozen in `STEP25_INITIAL_FINDINGS.md`. Every confirmed finding will retain a stable `AUD-XXX` identifier through prioritization, implementation, regression, commit traceability, and final verification.
