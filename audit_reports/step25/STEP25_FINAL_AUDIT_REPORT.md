# ToYouGen Step 25 Final Audit Report

Audit date: 2026-08-27  
Branch: `Development-step-25-full-project-audit-hardening`  
Step 24 source commit: `e2db9f9dd4fcf11bbeff0863d6f3ba5c86924c46`  
Qualified code commit: `1b4d4040c746759b497929abe680300c31dbea9a`  
Release decision: **QUALIFIED WITH DOCUMENTED LIMITATIONS**

## A. Executive conclusion

The Step 25 audit found ten reproducible defects or qualification gaps. No P0
finding was identified. All six P1 findings and both actionable P2 findings were
fixed and regression-protected. The remaining P2 item is an environmental
test-cache limitation mitigated by the final qualification command; the P3 item
is a historical handoff-count discrepancy that was documented without rewriting
immutable history.

The application is qualified for local production dogfood of the text and
Repurpose workflows on the audited Windows host. It is not given an unrestricted
production recommendation because real FFmpeg media integration, paid provider
smokes, the opt-in local visual provider, a fresh installer-created `.venv`, and
live GitHub publication could not be exercised in this environment.

Final acceptance evidence:

- `837 passed, 5 skipped` in `165.38s` from one clean, non-parallel full suite.
- `101 passed` in the explicit security, recovery, migration, history,
  concurrency, scale, and performance invariant suite.
- Five consecutive isolated passes of the strict 100-project `<150 ms` p95 gate
  after the listing-path optimization.
- A fresh offline fixture produced 34 knowledge items, five master/bundle
  products, five exports, one variant, one product line, 52 dependency edges,
  and zero network calls.
- Full browser edit -> visual replacement -> save -> preview -> validate ->
  approve -> export flow completed on an isolated Fact Card product.
- Two deterministic release builds were byte-identical and the archive manifest,
  paths, sizes, and all 620 tracked file hashes verified.

## B. Scope, method, and evidence boundaries

The audit covered architecture and source-of-truth boundaries; application and
domain behavior; recovery, backup, migrations, and immutable history; local API
security; provider privacy and cost truth; Windows paths and dependency bootstrap;
performance and concurrency; English/Russian UI; responsive behavior; keyboard
behavior available through the browser runner; generated PDFs, PNGs, ZIPs, and
listing assets; the video workflow; and Git/release integrity.

The initial inventory was frozen before the first product fix in
`STEP25_INITIAL_FINDINGS.md`. Later mandatory dogfood discoveries received new
stable IDs `AUD-008` through `AUD-010`; the frozen file was not rewritten.

All application dogfood used disposable roots under `output/`. No configured
production project, external marketplace, paid provider, or remote repository was
mutated. Generated evidence is intentionally ignored by Git.

## C. Baseline and audit delta

The verified Step 24 source was clean and is an ancestor of this branch. The
Step 23-to-Step 24 range contains 11 commits, not the 10 stated by the previous
handoff. Step 25 started from the exact Step 24 commit and contains a linear set
of focused audit/fix commits.

Baseline results before fixes:

- `833 passed, 5 skipped`, with one Windows pytest cache warning.
- Python compilation, frontend JavaScript syntax, repository language policy,
  and `pip check` passed.
- The deterministic product fixture completed and representative artifacts
  opened, but it exposed recovery, recommendation, and timeline truth defects.
- The Windows dependency checksum failed against the real checkout bytes.

Final delta at qualified code commit:

- Full suite increased to `837 passed, 5 skipped` and ran with the cache provider
  disabled and a fresh basetemp, without the baseline cache warning.
- The checked-out lock file SHA-256 exactly matches
  `aa9427c041856d4c080eae009bce215c465086867a8b49894fa4fd7bb280a63f`.
- Every top-level shipped frontend JavaScript file is syntax checked by CI.
- Push CI applies to all `Development-step-*` branches.

## D. Architecture and source-of-truth audit

The architecture remains layered and the browser/API shells delegate behavior to
application services rather than reimplementing domain state transitions.

| Concern | Authoritative source | Derived or immutable outputs | Audit result |
| --- | --- | --- | --- |
| Project registration | `projects/topics.yaml` in managed runtime, validated through the topic registry | Project cards and summaries | PASS |
| Project inputs | `projects/<topic>/topic.yaml`, `context.txt`, `config.yaml`, and approved local sources | Generated text/media state | PASS |
| Text artifacts | Immutable revisions and selected/approval pointers under `outputs/<topic>/text_factory` | Workspace projections and health | PASS |
| Quality truth | Revision-bound validation and fact-check reports | Readiness/status UI | PASS |
| Repurpose knowledge/products | Versioned `outputs/<topic>/repurpose/v1` store | Recommendations, variants, product lines, health | PASS |
| Buyer/marketplace exports | Immutable `exports/<topic>/repurpose/<product>/<export>` leaves | Download routes and history | PASS |
| Operator configuration | Validated settings plus platform secret store | Diagnostics/provider readiness | PASS |
| Recovery/backup | Registry plus runtime roots; manifest-bound backup archive | Recovery findings and restore results | PASS after `AUD-002`/`AUD-008` |

No second mutable source of approval, product revision, export identity, or
provider consent was found. Derived project summary caching is fingerprinted and
invalidates on nested output changes. The Step 25 performance fix batches only
direct-child discovery; present paths still pass through the existing validated
path and tree-fingerprint logic.

## E. Final finding resolution ledger

| ID | Severity | Final status | Resolution | Commit(s) | Closing evidence |
| --- | --- | --- | --- | --- | --- |
| AUD-001 | P1 | Fixed | Enforced LF for the dependency lock and made the real checksum an executable regression. | `5f973d6` | Worktree and recorded SHA-256 match; release gates pass. |
| AUD-002 | P1 | Fixed | Recovery now recognizes the Repurpose namespace and targets only incomplete export leaves. | `f356216` | Browser Diagnostics reports zero issues for healthy fixture; legacy and incomplete-leaf tests pass. |
| AUD-003 | P1 | Fixed | Missing recipe minimum is a hard blocker and create controls are disabled. | `f356216` | Browser shows `Blocked 34/100`; backend and UI contract tests pass. |
| AUD-004 | P2 | Fixed | Timeline slot titles remove leading date phrases; layouts render the date exactly once. | `f356216`, `1fd4af0` | Fresh A4 and Letter PDFs visually inspected after regeneration. |
| AUD-005 | P2 | Fixed | Generalized milestone CI trigger and syntax-checked every shipped frontend JS module. | `5f973d6` | Workflow contract tests and final Node syntax pass. |
| AUD-006 | P2 | Mitigated environmental limitation | Final qualification disables pytest cache and uses a fresh explicit basetemp. Preserved inaccessible historical temp evidence was not destructively removed. | N/A | Final full suite is warning-free. |
| AUD-007 | P3 | Documented | Recorded authoritative 11-commit Step 23-to-Step 24 range; preserved history. | N/A | `git rev-list --count` returns 11 and ancestry is valid. |
| AUD-008 | P1 | Fixed | Backup rehearsal and restore staging now use the existing Win32 long-path representation through creation, streaming copy, copytree, and cleanup. | `660b73d` | Real 381-file, 94,197,770-byte backup passes inspect, rehearsal, and duplicate restore. |
| AUD-009 | P1 | Fixed | Tablet topbar overflow is contained and Repurpose metrics collapse before becoming unreadable. | `4e8c8ac` | 390, 430, 768, 1024, 1280, and 1920 px checks show no document/main/metric overflow. |
| AUD-010 | P1 | Fixed | Project listing scans direct roots once and skips repeated resolve/stat probes for known-missing project roots. | `1b4d404` | Five consecutive strict performance passes; cache, ID, and path-safety regressions pass. |

No P0 or P1 finding remains open.

## F. Security, privacy, and adversarial review

The local HTTP server accepts loopback hosts only. Host and Origin validation,
defensive response headers, CSP, bounded JSON and binary request sizes, streaming
uploads, safe range downloads, sanitized filenames, and guarded identifiers are
covered by executable tests. Cross-project requests and path traversal are
rejected.

ZIP handling rejects absolute paths, traversal, duplicate names, encrypted or
symlinked release members, oversized entries, excessive expanded totals, and
unsafe compression ratios where applicable. All ten final Repurpose customer and
marketplace archives contained zero unsafe or duplicate member names.

Buyer packages contain only `customer_files`. Marketplace packages contain the
buyer ZIP plus `listing` and `previews`; internal seller metadata is not leaked to
the buyer ZIP. The extracted 25-file bundle buyer ZIP contained no listing or
internal tree.

Secrets remain outside regular settings payloads and are redacted in operator
surfaces. Remote HTTP/OpenAI configuration requires explicit hostname consent and
HTTPS where required. The audit found no committed credential or plaintext secret.

## G. API and contract audit

Workspace API routes remain thin adapters over application services. Unknown
fields, malformed JSON, unsafe IDs, cross-project references, stale optimistic
concurrency tokens, oversized bodies, and invalid download package selectors are
fail-closed. Download routes bind an exact product/export/package tuple and stream
only an existing immutable archive.

The browser-downloaded bundle buyer ZIP was written as
`Learning_Bundle_Customer_Files.zip`; its SHA-256
`bf557da4c111c0d4d01dcad4bb6bfa7175a0007564abc2e8f0a71223627ce845`
exactly matched the source export.

## H. Recovery, backup, migration, and data integrity

Recovery correctly distinguishes legacy exports from Repurpose export leaves.
Healthy exports no longer produce a destructive false positive. Incomplete
Repurpose remediation scopes to one export leaf rather than the whole namespace.

The actual post-fix backup exercise created a checksum-verified archive with 381
files, 94,197,770 uncompressed bytes, and 82,230,803 archive bytes. Inspection and
isolated rehearsal passed, then duplicate restore created `step25_restore_copy`
with generated state reset and without overwriting the source project.

Migration tests are idempotent, preserve existing approvals, fail closed on
selected-artifact mismatches, preserve approved Repurpose history/exports, and
mark legacy project state explicitly. Corrupt revision, approval, media, scene,
registry, and backup cases remain fail-closed. Atomic file/directory publication,
stale-write rejection, recovery, and cleanup tests pass.

## I. Windows, dependencies, and release bootstrap

The dependency lock is now byte-stable on Windows. `pip check` reports no broken
requirements. The repository language gate checked 556 permanent text files and
skipped 34 explicitly localized files before this report was added.

The public `build_release.ps1` correctly refused to run because this audit
worktree has no installer-created `.venv`; that is its documented precondition.
The same deterministic builder was executed directly with the available Python
runtime and then verified with the public package verifier.

The release model remains an honest Windows source bootstrap: it requires an
external Python/package index and does not claim embedded Python, FFmpeg,
wheelhouse, or offline installation.

## J. Provider, cost, and video workflow disposition

The resolver checked configured, environment, application-local, and PATH
locations. FFmpeg and ffprobe are absent on this host, and the UI truthfully shows
video tools as needing setup. No real-media result is claimed.

The isolated mock video pipeline and render/media validation suite passed 16
focused tests, including the complete canonical mock product path and failure
truth. Two real FFmpeg integration tests remain skipped for the explicit missing
tool condition.

No paid ElevenLabs or OpenAI call was authorized; those opt-in smoke tests remain
skipped. The opt-in local visual-provider smoke was also not run. Pricing/privacy
metadata and provider response validation were covered locally, but current paid
provider quality, latency, account access, and cost are outside this qualification.

## K. Concurrency, performance, and scale

Optimistic concurrency, stale-base rejection, immutable revision history, atomic
publication, job lifecycle/retry/cancellation/reload/recovery, scheduler resource
limits, and selective dependency invalidation passed.

Scale coverage includes 1,000 knowledge items, 50 masters, 36 variants, bounded
pagination/history, large streamed media/backup behavior, and the 100-project
listing/response-size contract. The final listing optimization removed repeated
missing-output probes without bypassing validation for present paths. Five fresh
process runs passed the `<150 ms` p95 gate; the complete project listing/cache/ID/
path-safety subset passed 25 tests.

## L. Mandatory Repurpose dogfood sequence

| Step | Action | Result |
| ---: | --- | --- |
| 1 | Launch isolated local app | PASS; loopback UI served with defensive headers. |
| 2 | Open existing project | PASS; fixture reopened after server restart. |
| 3 | Open Repurpose Studio | PASS in RU and EN. |
| 4 | Analyze knowledge | PASS; 34 items, deterministic, zero network calls. |
| 5 | Inspect provenance/review state | PASS; source-bound knowledge and review status present. |
| 6 | Create Fact Card Set | PASS; flagship fixture plus browser-created product path exercised. |
| 7 | Edit product and slot copy | PASS; UI became Unsaved and preserved entered values. |
| 8 | Replace an approved visual | PASS; first card changed from approved visual 1 to visual 2 with rights confirmation retained. |
| 9 | Save | PASS; immutable product history advanced from two to three revisions and status returned to Saved. |
| 10 | Preview | PASS; authoritative A4 preview rendered at 960x1358 with three pages. |
| 11 | Validate | PASS; zero blockers, one explicit local-marketplace-profile warning. |
| 12 | Approve | PASS; current revision became approved and reproducible. |
| 13 | Export | PASS; a second immutable Fact Card export was created. |
| 14 | Browser-download buyer ZIP | PASS; bundle download completed through the real route. |
| 15 | Extract buyer ZIP | PASS; 25 files, no seller listing/internal content. |
| 16 | Timeline Poster | PASS; A4 and Letter exported and visually rechecked after date fix. |
| 17 | Illustrated Mini Guide | PASS; A4/Letter, 17 pages each; cover and content pages inspected. |
| 18 | Quiz/Worksheet Pack | PASS; questions, answer key, and worksheet inspected. |
| 19 | Bundle | PASS; exact four approved member revisions and 25 buyer files. |
| 20 | Listing copy | PASS; versioned local marketplace profile and warning are explicit. |
| 21 | Mockups and package | PASS; hero/contents mockups inspected; seller and buyer packages separated. |
| 22 | Restart and reopen | PASS; project, products, exports, diagnostics, and status survived restart. |
| 23 | Upstream change/selective stale | PASS through dependency-graph and stale-history regressions; only affected consumers become stale. |
| 24 | Historical export unchanged | PASS; original buyer ZIP retained SHA-256 `dda33a208d28dad6c78a0e2457d977eb81ece2439186323a3ad095737376bb83`; new edited export is `6430be997dbb838ba964a1578adcc4b1eaea4469e5fc1d3fdb7bf4455c07e04b`. |

## M. Generated artifact and package review

The fresh final fixture produced:

- Fact Card Set: three A4 pages, three Letter pages, individual PNG cards, print
  previews, listing preview, and buyer/seller packages.
- Timeline Poster: one A4 and one Letter page. The post-fix render shows each date
  once in its dedicated label; titles no longer repeat `In <date>`.
- Illustrated Mini Guide: 17 A4 and 17 Letter pages. Cover and interior pages were
  inspected for crop, typography, and overflow.
- Quiz/Worksheet Pack: three A4 and three Letter pages containing questions,
  answer key, and matching worksheet.
- Bundle: four exact member revisions, buyer README/files, listing material, and
  marketplace previews.

All final product archives had zero path traversal, absolute/backslash paths, or
duplicate names. Customer and marketplace inventories were distinct. Visual
inspection found no clipping or page-boundary failure in the representative
outputs. Marketplace copy is a deterministic local profile, not a claim of live
platform-rule validation.

## N. Browser, responsive, localization, and keyboard audit

Required widths were exercised against the actual Repurpose view:

| Viewport | Document width | Main overflow | Metrics layout | Result |
| --- | ---: | --- | --- | --- |
| 390x844 | 375 | No | 1 column | PASS |
| 430x900 | 415 | No | 1 column | PASS |
| 768x900 | 768 | No | 2 columns | PASS after `AUD-009` |
| 1024x768 | 1024 | No | 2 columns | PASS after `AUD-009` |
| 1280x720 | 1280 | No | 4 columns | PASS |
| 1920x1080 | 1920 | No | 4 columns | PASS |

Live switching produced the expected localized Repurpose Studio title in both
EN and RU, with correct pressed-state semantics. The blocked Person Card recommendation is
disabled and explains the four-item minimum in RU. Focus-visible styling and
static accessible-name/touch-target contracts pass. The browser runner
successfully exercised physical Escape dismissal and focus restoration for the
tutorial. Its Tab/Enter synthesizer did not advance focus/action reliably, so
full physical keyboard traversal remains a documented manual-check item; no
application exception or focus loss was observed.

## O. Regression evidence and scorecard

Final commands and results:

| Gate | Result |
| --- | --- |
| Full pytest, fresh basetemp, no cache provider | `837 passed, 5 skipped in 165.38s` |
| High-risk invariant suite | `101 passed in 74.06s` |
| Focused backup regression | `4 passed` plus real backup/restore dogfood |
| Focused timeline/render regression | `12 passed` plus A4/Letter visual review |
| Responsive UI contracts | `3 passed` plus six browser widths |
| Video mock/render/media suite | `16 passed` |
| Listing/cache/ID/path-safety subset | `25 passed`; strict gate passed 5/5 fresh runs |
| Python compile | PASS |
| All shipped frontend JS syntax | PASS |
| Repository language policy | PASS |
| `pip check` | PASS |
| Lock checksum | PASS |
| Deterministic release and manifest verification | PASS |

Score scale: 0 = absent, 1 = critical, 2 = weak, 3 = usable with material risk,
4 = strong, 5 = independently complete for the audited scope.

| Area | Score | Rationale |
| --- | ---: | --- |
| Architecture/source of truth | 4.7 | Layered services, immutable revisions, explicit derived caches. |
| Functional completeness | 4.6 | Text and Repurpose dogfood complete; real media tool absent. |
| Correctness/state transitions | 4.8 | Validation/approval/export and blocker truth verified. |
| Data integrity/history | 4.8 | Atomic writes, optimistic concurrency, immutable history and hashes. |
| Security/privacy | 4.7 | Strong loopback, path, body, secret, and provider-consent controls. |
| API/contracts | 4.7 | Thin routes, strict payloads, safe exact downloads. |
| Recovery/backup | 4.8 | Real deep-path backup/rehearsal/restore plus scoped recovery. |
| Migrations/compatibility | 4.7 | Idempotent, fail-closed, history-preserving tests. |
| Windows/path behavior | 4.6 | Lock and deep backup fixed; fresh installer not executed. |
| Providers/cost truth | 4.1 | Privacy/cost contracts strong; paid/local smokes not run. |
| Concurrency/atomicity | 4.7 | Scheduler, job, stale-write, and publication invariants pass. |
| Performance/scale | 4.7 | Scale suites pass and flaky listing path was optimized. |
| UI/UX/accessibility | 4.5 | Responsive/localized flow strong; full physical Tab traversal remains manual. |
| Localization | 4.8 | EN/RU key parity, live switching, and permanent-language policy pass. |
| Artifact/product quality | 4.7 | Flagship PDFs/PNGs/ZIPs inspected; platform profile remains local. |
| Release/Git/operations | 3.9 | Deterministic verified package; no live GitHub auth or fresh `.venv`. |
| **Overall** | **4.6 / 5** | Strong local production dogfood qualification with explicit external limitations. |

## P. Remaining risks and prioritized backlog

1. Install FFmpeg/ffprobe through a supported configured or application-local
   location and run both real-media integration tests on a short-path Windows
   runtime before qualifying video production.
2. Run the public installer/bootstrap in a fresh Windows user profile with network
   access, then invoke `build_release.ps1` from its created `.venv`.
3. Run paid OpenAI/ElevenLabs and local visual-provider smokes only with explicit
   authorization, bounded budgets, and disposable input.
4. Perform a human keyboard-only pass covering Tab/Shift+Tab across every global
   and Repurpose control, because the audit runner reliably exercised Escape but
   not sequential Tab/Enter synthesis.
5. Re-check current marketplace rules immediately before any real listing; the
   bundled profile is intentionally versioned and local.
6. Authenticate GitHub, fetch/compare the remote branch, and push this linear
   branch normally. Do not force-push, merge, tag, release, or delete branches as
   part of Step 25.
7. Optionally add a network-backed dependency vulnerability scanner to CI. The
   current audit proves lock integrity and dependency consistency, not a live
   vulnerability database query.

## Q. Release and Git recommendation

**QUALIFIED WITH DOCUMENTED LIMITATIONS**

The qualified release payload was built twice from code revision
`1b4d4040c746759b497929abe680300c31dbea9a`:

- Archive: `ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip`
- SHA-256: `3f6faf12450b02910d6a49a07e2b7eb7665510dc90bae823b0ae3bd0ba568731`
- Size: 7,776,357 bytes
- Manifested tracked files: 620, plus one release manifest member
- Expanded size: 12,778,642 bytes
- Intended tag in metadata: `v1.0.0-rc.1` (no tag was created)

The package is qualified as a deterministic Windows source bootstrap for local
dogfood. It is not an offline bundle and does not embed Python or FFmpeg.

The local branch is linear and preserves Step 24. Live remote verification and
publication are blocked because the host has no saved GitHub credential and no
`gh` executable. A normal push is appropriate once credentials exist; force push,
history rewriting, merge, tag, or release creation is not recommended by this
audit.
