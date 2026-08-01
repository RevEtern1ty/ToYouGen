# ToYouGen Production Quality Build Baseline

Date: 2026-08-01
Base branch: `Development-step-19-release`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`
Target branch: `Development-step-20-production-quality`
Release under test: `1.0.0-rc.1`
Audit score: 64/100

## Purpose

This document records the independently reproduced Phase 0 baseline for the production-quality program. No product source, configuration, dependency, runtime project, or user data was changed before this evidence was collected. Paid provider smoke variables were absent and no paid provider request was sent.

The complete 31-page audit was read from `audit_input/ToYouGen_Improvement_Audit_2026-08-01.pdf`. The copied input has SHA-256 `1A081E915638E34BB63A6D9F62136D17F21FAD744E29F289332E2C317FFE5B2C`, matching the previously delivered audit PDF exactly.

## Repository State

| Item | Reproduced value |
|---|---|
| Workspace | `C:\Users\QBIT PC\.codex\worktrees\9a21\ToYouGen` |
| Base branch | `Development-step-19-release` |
| Starting HEAD | `0a17345152a993a4042013fe0c637e9f62ce961a` |
| Last commit | `0a17345 docs(audit): add final release readiness report` |
| Tracked worktree diff | Empty |
| Index diff | Empty |
| Known untracked files | Four prior audit deliverables under `audit_reports/improvement/` |
| Untracked user runtime files | None; runtime roots are ignored and were not changed |
| Git tags | None |
| Stashes | Seven pre-existing stashes; inspected read-only and not modified |
| Target branch creation | Created from the exact audited revision after read-only verification |

The four untracked files were produced by the preceding audit task, not by a user runtime. They were preserved in place and are being committed separately from product behavior. This was safer than deleting, stashing, or relocating user-visible deliverables.

## Toolchain

| Tool | Version or path |
|---|---|
| Python | 3.14.0 (`.venv\Scripts\python.exe`) |
| pytest | 9.1.1 |
| pluggy | 1.6.0 |
| Node.js | v24.12.0 |
| Windows PowerShell | 5.1.26100.8875 |
| FFmpeg | 8.1.2 essentials build |
| ffprobe | 8.1.2 essentials build |
| FFmpeg path | `output\.toyougen\tools\ffmpeg-8.1.2-essentials_build\bin\ffmpeg.exe` |
| ffprobe path | `output\.toyougen\tools\ffmpeg-8.1.2-essentials_build\bin\ffprobe.exe` |

## Test Isolation Review

- The test suite uses `tmp_path`, monkeypatching, local HTTP servers, fake providers, and isolated roots.
- OpenAI paid smoke requires `TOYOUGEN_OPENAI_SMOKE=1`.
- ElevenLabs paid smoke requires `TOYOUGEN_ELEVENLABS_SMOKE=1`.
- The visual provider smoke requires `TOYOUGEN_VISUAL_PROVIDER_SMOKE=1`.
- None of these opt-in variables was present.
- Baseline browser testing used `C:\tgtest\phase0-browser-runtime` after an isolated schema migration.
- The browser test created only the temporary `audit_demo` project.
- The localhost QA server was stopped and its browser tab was finalized.

## Short-Path Test Baseline

Command:

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
.\.venv\Scripts\python.exe -m pytest tests -p no:cacheprovider `
  --basetemp C:\tgtest\phase0-9a21-short2
```

Result:

- collected: 568
- passed: 563
- failed: 0
- errors: 0
- skipped: 5
- duration: 31.09 seconds
- environment: Windows, Python 3.14.0, pytest 9.1.1

Skip reasons:

1. ElevenLabs paid smoke is explicitly opt-in.
2. OpenAI paid smoke is explicitly opt-in.
3. Two real FFmpeg tests skip when no explicit resolver path is exposed to pytest.
4. Local visual provider smoke is explicitly opt-in.

### Test discovery defect

The plan's command without an explicit `tests` path was also executed. It collected 568 intended tests but attempted to recurse through ignored runtime directories under `data`, `output`, `exports`, and `backups`, then stopped with 27 collection `PermissionError` entries. The current repository has no pytest configuration that limits discovery to `tests/`. Phase 7 CI configuration must make the safe test root explicit so the documented command cannot traverse runtime data.

## Long-Path Reproduction

A calibrated `--basetemp` length of 83 characters allowed pytest fixtures to initialize while forcing ToYouGen's deeper application paths beyond the conventional Windows limit.

Command shape:

```powershell
$longRoot = 'C:\tgtest\p0-' + ('x' * 70)
.\.venv\Scripts\python.exe -m pytest tests -p no:cacheprovider `
  --basetemp $longRoot
```

Result:

- collected: 568
- passed: 560
- failed: 3
- skipped: 5
- duration: 28.65 seconds

The failures were:

1. `test_complete_browser_backend_first_video_workflow`
2. `test_critical_selective_regeneration_and_quality_e2e`
3. `test_quality_status_uses_report_for_exact_current_revision`

All three failures reached deep quality-report paths. `Path.replace` raised `FileNotFoundError` while publishing an atomic sibling under paths containing `text_factory/artifacts/final_script/quality/validation/<revision>/...`.

An intentionally extreme base root length of 217 characters was also tested. It caused pytest's own per-test directory creation to fail before meaningful product operations. This proves that the final 320-character matrix needs a path-aware test harness rather than a 320-character literal pytest base directory.

The historical audit recorded 4 failures and 5 errors under a different long-root shape. The exact count differs, but the root cause and affected product paths remain applicable.

## Real FFmpeg Baseline

Command:

```powershell
$env:TOYOUGEN_FFMPEG_PATH = '<repository-local ffmpeg.exe>'
$env:TOYOUGEN_FFPROBE_PATH = '<repository-local ffprobe.exe>'
.\.venv\Scripts\python.exe -m pytest `
  tests\test_real_ffmpeg_rendering.py `
  tests\test_subtitle_rendering.py `
  tests\test_media_validation.py `
  -p no:cacheprovider --basetemp C:\tgtest\phase0-9a21-ffmpeg
```

Result:

- collected: 12
- passed: 12
- failed: 0
- skipped: 0
- duration: 1.58 seconds

The media implementation is operational. IMP-014 remains open because normal discovery does not expose the existing repository-local tools consistently to Doctor, tests, CLI, UI, and jobs.

## Browser Baseline

The application was started on `127.0.0.1:18766` with an isolated migrated runtime. Console warnings and errors were empty.

### Doctor screen

| Viewport | Document/body width | Horizontal overflow | Visible controls below 44x44 |
|---|---:|---|---:|
| 1280x720 | 1280 | No | 10 of 11 |
| 1920x1080 | 1920 | No | 10 of 11 |
| 390x844 | 424 | Yes | 8 of 10 |

The 390x844 header was clipped and exposed horizontal scrollbars.

### Empty project workspace

| Viewport | Document overflow | Internal horizontal overflow | Controls below 44x44 |
|---|---|---|---:|
| 1280x720 | No | None observed | 22 of 25 |
| 1920x1080 | No | None observed | 22 of 25 |
| 768x1024 | No | Project crumb and metrics | 22 of 25 |
| 390x844 | No | Topbar and 1,056-pixel workspace navigation | 21 of 23 |

The empty project reproduced the false status contract:

- Sources: `GENERATED` with no sources.
- Audio: `GENERATED` with no audio.
- Visuals: `GENERATED` with no assets.
- Render: `GENERATED` in navigation while the page reports `BLOCKED`.
- History: `GENERATED` without meaningful history.
- Export: `GENERATED` without an export.
- Prompts and Settings: `APPROVED` by frontend defaults.

The Render page correctly listed its internal blockers: approved final script required and FFmpeg/ffprobe unavailable. The contradiction proves that frontend navigation state is not backend truth.

## First-Video Export Baseline

Export inspected read-only:

`exports/memory_false_rehearsal/export_20260731T210925Z_ac88e023`

| Check | Result |
|---|---:|
| Files | 117 |
| Total bytes | 96,604,687 |
| Manifest hashes | 116 |
| Verified hashes | 116/116 |
| Missing or mismatched | 0 |
| Final MP4 bytes | 65,173,333 |
| Manifest validation status | `passed` |
| Manifest fact-check status | `passed` |
| Manifest publish readiness | `READY` |

The package is intact. Its positive factual status remains unsafe because the existing localized fact matcher and extraction coverage are insufficient.

## Disk Inventory

| Area | Files | Bytes |
|---|---:|---:|
| `data` | 5 | 4,380 |
| `output` | 3,266 | 1,465,744,022 |
| `exports` | 289 | 165,528,362 |
| `backups` | 411 | 14,489,518 |
| files under render paths | 319 | 853,321,483 |
| files under audio paths | 186 | 121,290,298 |
| files under visual paths | 302 | 3,752,087 |

The inventory was read-only. No cleanup was run against real data.

## English-Only Baseline

Tracked text files containing Cyrillic: 12.
Total Cyrillic characters: 30,503.
Non-ASCII tracked filenames: 0.

| File | Cyrillic characters |
|---|---:|
| `audit_reports/final/ToYouGen_Final_Audit_2026-08-01.md` | 6,821 |
| `CHANGELOG.md` | 743 |
| `docs/FIRST_VIDEO_PRODUCTION_REHEARSAL.md` | 79 |
| `docs/FIRST_VIDEO_RELEASE_REPORT.md` | 6,259 |
| `docs/RELEASE_BACKUP.md` | 1,173 |
| `docs/RELEASE_INSTALLATION.md` | 2,424 |
| `docs/RELEASE_TROUBLESHOOTING.md` | 1,516 |
| `docs/RELEASE_UPDATE.md` | 1,540 |
| `docs/STEP10_INTEGRATION_VERIFICATION.md` | 2,928 |
| `docs/STEP18_HARDENING_REPORT.md` | 4,152 |
| `docs/STEP19_RELEASE_REPORT.md` | 2,867 |
| `README.md` | 1 |

The final audit report is an allowed user-facing deliverable. The permanent technical documents remain violations until Phase 7. The 79 characters in the production rehearsal are expected localized sample content but still require an explicit allowlist reason.

## Finding Applicability

The repository exactly matches the audited revision. No newer commit supersedes an audit finding. IMP-001 through IMP-025 therefore remain applicable at the start of the target branch.

Additional Phase 0 evidence not explicitly numbered in the audit:

- pytest root discovery is not constrained and can traverse runtime directories;
- the documented `C:\tgtest\<phase>` command requires the parent directory to exist;
- an extremely long pytest base directory tests pytest itself rather than ToYouGen, so the long-path matrix needs a purpose-built harness.

## Phase 0 Gate

Phase 0 evidence is complete:

- the audit was read in full;
- the exact base branch and HEAD were verified;
- tracked worktree and index were unchanged;
- short-path, long-path, and real-media results were reproduced;
- browser behavior was reproduced at the required viewports;
- first-video manifest integrity was verified;
- disk and language inventories were recorded;
- no paid call was made;
- the target branch was created at the exact audited revision;
- the master issue matrix was initialized.

No production-quality release claim is made at this phase.
