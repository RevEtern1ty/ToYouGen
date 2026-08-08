# Step 18: Comprehensive Hardening and Debugging

Verification date: 2026-08-01

Branch: `Development-step-18-hardening`

Mode: local Windows, no paid API calls

## Historical outcome

The Step 18 release gate passed with 556 tests passed and 3 opt-in live-provider
tests skipped in 31.94 seconds. Two real FFmpeg tests passed. The full browser
workflow from project creation through a ready export completed in 3.62 seconds.
No known Critical or High defect, data-loss defect, traversal path, or invalid-
video export path remained at that stage.

This report preserves Step 18 evidence. Current release qualification and
performance results supersede its recommendation and counts.

## Environment

- Windows and PowerShell;
- Python 3.14.0 in `.venv`;
- pytest 9.1.1;
- Node.js v24.12.0;
- Git 2.49.0.windows.1;
- FFmpeg/ffprobe 8.1.2 essentials build;
- loopback-only UI at `127.0.0.1`;
- Doctor `READY_WITH_WARNINGS` because global TTS was not configured.

## Gate evidence

```powershell
.\.venv\Scripts\python.exe -m compileall -q core ui tests
node --check ui\frontend\app.js
node --check ui\frontend\api.js
node --check ui\frontend\state.js
node --check ui\frontend\views.js
.\.venv\Scripts\python.exe -m pytest -q --durations=15 --basetemp .s18g
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_toyougen.ps1 -Port 8878 -NoBrowser
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_toyougen.ps1
```

| Check | Historical result |
|---|---:|
| Python compileall | PASS, 266 files |
| JavaScript syntax | PASS, 4 files |
| ASCII/docs/CLI/UI contracts | 45 passed |
| Initial full suite | 544 passed, 3 skipped |
| Security and data safety | 201 passed, 2 skipped |
| E2E normal/reverse order | 39 passed each |
| Final full suite | 556 passed, 3 skipped |
| Real H.264/AAC and crossfade | 2 passed |
| Launcher health and stop | PASS |
| Backup/create/inspect/restore | PASS |
| Desktop and 390x844 mobile UI | PASS, no overflow |
| XSS/HTML probe | PASS, payload remained text |

The three skips were opt-in live or paid-provider tests. No paid request ran.

## Security and correctness fixes

### H-01: cross-origin local administrative API access

Legacy endpoints accepted JSON as `text/plain`, and bind host could be outside
loopback. The fix restricted hosts to loopback, required `application/json`,
validated Origin, Sec-Fetch-Site, and Host, rejected cross-site mutations,
disabled API caching, and added CSP and defensive headers.

### H-02: project-root escape through link-like paths

A common `is_link_like()` check now rejects symlinks, junctions, and reparse
points before read, duplicate, backup, recovery, or recursive deletion. Python
3.10 uses the Windows reparse attribute when `Path.is_junction()` is absent.

### H-03: unbounded backup memory and archive expansion

Backup, inspection, restore, and hashing became streaming operations. File,
member, manifest, total-expanded-size, and compression-ratio limits are enforced;
the central directory is compared with the manifest before publication.

### M-01 through M-06

- Local HTTP provider error bodies are bounded.
- Audio, visual, and thumbnail hashing is streamed.
- Scene workspace assembly reuses validated DTOs and revision identity.
- Visual revision paths use the verified index instead of repeated globbing.
- Atomic staging names remain short in deep Windows paths.
- Mobile layout, focus indicators, and icon-button accessible names were fixed.

No Critical defect was found; all High and material Medium findings were fixed
and received regression coverage.

## Historical performance evidence

| Scenario | Step 18 result |
|---|---:|
| List 100 projects | 105.508 ms |
| Workspace, 100 scenes, before fix | 146,346.813 ms |
| Workspace, 100 scenes, after fix | 2,304.704 ms |
| Save/load 5,373,952-byte final script | 53.514 / 34.594 ms |
| List 1,001 revisions, before/after | 7,384.396 / 5,358.480 ms |
| Load 500 visuals, before/after | 8,091.061 / 3,378.373 ms |
| Hash 128 MiB audio, peak memory after | 99.091 ms / 2.136 MiB |
| Build/serialize one-hour 100-scene plan | 0.109 / 4.517 ms |
| SHA-256 of 128 MiB export | 93.111 ms |
| Backup 128 MiB project | 410.684 ms |
| Reopen production workspace in browser | 304 ms |

Phase 6 later replaced the large-workspace and history paths with bounded
summaries, pagination, and explicit p95 gates; use
`CREATIVE_QUALITY_WORKFLOW.md` and the current qualification report for release
decisions.

## Residual risks recorded at Step 18

- Live OpenAI and ElevenLabs tests were not authorized and remained unqualified.
- Global TTS was not configured; manual/local audio and export worked.
- The API intentionally lacked remote authentication because it was loopback-
  only and must not be exposed through a proxy.
- CSP retained `style-src 'unsafe-inline'` for existing style attributes while
  inline script execution remained prohibited.

The Step 18 recommendation was GO to release-candidate packaging, subject to a
defined Windows delivery model and independent final qualification. Those later
gates are documented separately.
