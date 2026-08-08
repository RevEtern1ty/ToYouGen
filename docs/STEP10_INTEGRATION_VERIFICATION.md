# Step 10: Independent Browser MVP Integration Verification

## Outcome

Step 9 was independently verified and accepted as the working baseline for the
next production stage. The full test suite, Python compilation, JavaScript
syntax checks, real localhost HTTP smoke, and responsive UI smoke passed. Two
reproducible HTTP-boundary defects were fixed and covered by regression tests.

No paid provider call or mutation of a real user project occurred. The synthetic
`step10_visual_check` project, its job records, and temporary directories were
removed after verification.

## Audited Git baseline

| Item | Verified value |
|---|---|
| Step 8 base | `33073c9` (`Development-step-8-selective-regeneration`) |
| Step 9 source | `29784f2` (`Development-step-9-mvp-ui-export`) |
| Step 9 commit count | 14 |
| Step 10 policy commit | `a16517b` |
| Verified implementation HEAD | `120c1e2` |
| Verification branch | `codex/step10-integration-verification` |
| Recommended next branch | `Development-step-11-production-rehearsal` |

The merge base, fourteen-commit sequence, Browser MVP diff scope, whitespace,
unmerged paths, and reachable Git objects were checked. Only old dangling
objects were reported by `git fsck --no-reflogs`.

## Runtime-state policy

`topics.yaml`, `data`, `output`, `exports`, and `core/config/app.local.yaml` are
local runtime state and are not tracked. `topics.example.yaml` is the tracked
schema example. A fresh clone works without `topics.yaml`: the missing registry
is treated as empty and is atomically created on first project registration.
Stale registry entries fail closed and require the normal exact-confirm cleanup.

## Environment and commands

The worktree used an isolated `.venv` from `requirements.txt`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m cli.main doctor
```

The audited environment reported Python 3.14.0, PyYAML 6.0.3, pytest 9.1.1,
fpdf2 2.8.7, Pillow 12.3.0, and no legacy PyFPDF namespace.

Application launch:

```powershell
.\.venv\Scripts\python.exe -m ui.app --host 127.0.0.1 --port 8765
```

Test and syntax gate:

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp=.t
.\.venv\Scripts\python.exe -m compileall -q core cli ui
node --check ui\frontend\app.js
node --check ui\frontend\views.js
node --check ui\frontend\api.js
node --check ui\frontend\state.js
```

Historical result: 464 collected, 464 passed, zero failures, skips, or warnings
in 22.00 seconds. This is Step 10 evidence, not the current release count.

## HTTP and workflow verification

The real server at `127.0.0.1:8876` covered the shell plus project, workspace,
context, provider, prompt, outline, scene, script, job, asset, readiness, and
export endpoints. Negative cases verified structured errors for malformed JSON,
wrong content type, oversized JSON, unsupported methods, and unknown API paths.
Editorial operations used `WorkspaceApi`; no CLI subprocess was used as a
backend shortcut.

The isolated end-to-end test covered project creation, context, prompt preview,
mock outline, scene generation/reorder/approval, selective scene scripting,
final assembly, revision-bound validation and fact check, representative media,
atomic first-video export, and service reconstruction with persisted state.

Data-safety coverage included stale-draft conflicts, approval preservation,
revision restore, traversal rejection, asset signature and size validation,
active-job deletion guards, atomic writes, interrupted-write rollback, stale
registry handling, and fail-closed malformed records.

## Responsive UI evidence

| Viewport | Horizontal overflow | Primary action | Console |
|---|---|---|---|
| 1280x720 | none | Save visible | clean |
| 1920x1080 | none | Save visible | clean |
| 390x844 | none | Save visible | clean |

The mobile project rail collapsed correctly, workspace navigation remained
available, and editor text remained readable. Empty, generated, job, history,
and export-readiness states were inspected. Dirty-navigation and `beforeunload`
guards had frontend contract coverage.

## Defects fixed

### P2: unsupported methods returned HTML 501

Unknown HTTP methods previously bypassed the API envelope. `UIHandler` now sends
them through the method matcher so supported paths return structured
`METHOD_NOT_ALLOWED` with allowed methods.

### P2: unknown API paths used a legacy error shape

Unknown `/api/*` paths now return the common `NOT_FOUND` envelope. Non-API
legacy responses were unchanged.

### P2: Windows TCP reset could hide a structured 413

For a small overage, the server now drains only immediately available request
bytes with a 100 ms bound before returning the JSON error. A header-only large
request still receives an immediate 413 without waiting for the declared body.

## Historical limitations

- Only mock/local providers were exercised; no paid provider was called.
- The server was and remains a loopback single-user application without remote
  authentication or authorization.
- Production text, TTS, visuals, and rendering were deliberately assigned to
  later stages.
- Terminal job-history retention was identified as a later hardening concern.

Step 10 recommended proceeding to the production rehearsal. Later reports
supersede its historical performance and release-readiness conclusions.
