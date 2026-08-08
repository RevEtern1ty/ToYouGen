# ToYouGen Production Quality Issue Matrix

Initialized: 2026-08-01
Starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`
Working branch: `Development-step-20-production-quality`

## Status Definitions

- `OPEN`: reproduced or confirmed; implementation has not started.
- `IN_PROGRESS`: implementation exists but the issue gate is not fully proven.
- `CLOSED`: all required behavior, tests, documentation, migration, and phase gate evidence are complete.
- `ACCEPTED_RISK`: an external or non-automatable limitation has a named owner, scope, and expiry.
- `NOT_APPLICABLE`: evidence proves that the issue does not apply to the current revision.

An issue is not marked `CLOSED` because code was written. It is closed only when the issue-specific acceptance evidence and the containing phase gate are complete.

## Master Register

| ID | Priority | Phase | Initial evidence | Status | Closing commit |
|---|---|---:|---|---|---|
| IMP-001 | P0 | 1 | Fabricated Russian claim can be `supported` from year/name overlap | CLOSED | `e69afa1` |
| IMP-002 | P0 | 1 | Export does not require a fresh content-quality report | CLOSED | `4af594a` |
| IMP-003 | P1 | 3 | Legacy media path is mock-only; browser media path is real | CLOSED | `7ad79c3`, `d1dd756` |
| IMP-004 | P1 | 2 | 3 failures under calibrated 83-character test root | CLOSED | `f11bbb7` |
| IMP-005 | P1 | 4 | Empty project displays false generated/approved states | CLOSED | `5694002`, `4f47eef` |
| IMP-006 | P1 | 2 | No complete retention policy; output exceeds 1.46 GB | CLOSED | `f11bbb7`, `e87ab17` |
| IMP-007 | P1 | 2 | Upload handler reads up to 500 MB into memory | CLOSED | `f11bbb7`, `e87ab17` |
| IMP-008 | P1 | 2 | Ad-hoc job threads lack a shared resource budget | CLOSED | `e87ab17` |
| IMP-009 | P1 | 5 | `local_http` text mode accepts remote HTTPS | CLOSED | `eb1e172`, `b1293d5` |
| IMP-010 | P1 | 4 | 390x844 Doctor overflow; most controls below 44x44 | CLOSED | `4f47eef` |
| IMP-011 | P1 | 5 | No authorized live provider qualification evidence | CLOSED | `eb1e172` |
| IMP-012 | P2 | 5 | Provider secrets are persisted in plaintext JSON | CLOSED | `eb1e172` |
| IMP-013 | P2 | 2 | `video.max_duration_sec` is not enforced by render | CLOSED | `c80b5c6` |
| IMP-014 | P2 | 2 | Existing FFmpeg is skipped without explicit environment paths | CLOSED | `e87ab17` |
| IMP-015 | P2 | 6 | Baseline `/api/projects` p95 exceeded the target | CLOSED | `1dc59ee`, `c28600f`, `84776fa` |
| IMP-016 | P2 | 4 | Frontend polls jobs every second while idle or hidden | CLOSED | `4f47eef` |
| IMP-017 | P2 | 6 | First-video visual assets remain static for about 20-33 seconds | CLOSED | `f128a80`, `8b1af99`, `a771200`, `ddf60b5` |
| IMP-018 | P2 | 1 | English regexes evaluate localized hooks, CTA, and transitions | CLOSED | `e69afa1` |
| IMP-019 | P2 | 7 | Source bootstrap may be mistaken for an offline Windows bundle | CLOSED | `d353a8d`, `a159fc1`, `3c808cb` |
| IMP-020 | P2 | 7 | 12 tracked text files contain 30,503 Cyrillic characters | CLOSED | `df8545a`, `2e722ce`, `21872b2` |
| IMP-021 | P2 | 4 | Uninitialized direct UI run shows migration-required state | CLOSED | `4f47eef` |
| IMP-022 | P2 | 5 | Provider prices are hard-coded without effective dates | CLOSED | `eb1e172` |
| IMP-023 | P2 | 4 | Workspace exposes 15 flat technical tabs | CLOSED | `5694002`, `4f47eef` |
| IMP-024 | P3 | 3 | Tk and browser UI layers duplicate builders and runners | CLOSED | `d1dd756` |
| IMP-025 | P3 | 3 | Zero-static-import stubs and duplicate helpers need dynamic-use review | CLOSED | `99c0407` |

## Detailed Issue Records

### IMP-001 - Multilingual factual safety

- **Verified evidence:** `evidence_matcher.py` uses ASCII-oriented token extraction and English stopwords. A fabricated Russian claim sharing `1974` and `Loftus` with unrelated evidence received `supported` with confidence `0.875`. The first-video script has 1,041 words but only four extracted claims.
- **Root cause:** sentence segmentation, claim extraction, tokenization, stopwords, and overlap scoring assume English/Latin text and do not enforce meaningful-token or source-span coverage.
- **Affected files:** `core/production/content/script_fact_check/claim_extractor.py`, `evidence_matcher.py`, report domain/validation/store code, quality action service, fact-check tests.
- **Chosen design:** deterministic Unicode normalization and segmentation, language detection/inheritance, locale stopwords, meaningful-token coverage, exact source spans, contradiction checks, explicit confidence components, versioned matcher metadata, and fail-closed verdicts.
- **Migration impact:** old fact reports remain readable only as legacy evidence but are not export-eligible; regeneration creates the new schema.
- **Tests:** at least 30 RU/UK/EN adversarial fixtures, exact source-span assertions, number/name-only rejection, negation and changed-number cases, suspicious extraction coverage.
- **Documentation:** quality model, architecture, release gates, issue matrix, handoff.
- **Status / commit:** CLOSED / `e69afa1`.
- **Closing evidence:** 32 multilingual adversarial and exact-span tests pass;
  the full offline suite passes with 618 passed and 5 skipped. Reanalysis of the
  first-video script returns five `insufficient` claims and suspicious
  extraction instead of unsafe support. Its schema-1 report is export-ineligible.
- **Remaining limitation:** deterministic lexical safety will not replace semantic editorial review or a future NLI reranker.

### IMP-002 - Fail-closed export quality gate

- **Verified evidence:** first-video export readiness requires validation/fact evidence but does not require a fresh content-quality report bound to the same approved revision and hash.
- **Root cause:** export readiness predates the content-quality service and has no versioned cross-report freshness contract.
- **Affected files:** `core/application/export/first_video_export_service.py`, export domain models, workspace API handlers, manifests, export tests.
- **Chosen design:** versioned `ExportReadinessContract`, machine-readable blockers, `NOT_READY`/`READY_WITH_WARNINGS`/`READY`, strict revision/hash/schema freshness, media validation, and scoped auditable human overrides.
- **Migration impact:** existing exports remain immutable; new exports require regenerated reports. Legacy reports cannot satisfy the new gate.
- **Tests:** missing/stale/mismatched reports, contradiction, insufficient evidence, schema mismatch, valid and invalid overrides, blocker response and manifest audit trail.
- **Documentation:** quality gate, operator remediation, release gates.
- **Status / commit:** CLOSED / `4af594a`.
- **Closing evidence:** 13 readiness/override regressions and the complete
  browser backend export workflow pass. Missing, stale, mismatched, legacy,
  suspicious, contradicted, insufficient, and content-blocked states all fail
  closed with structured blockers; accepted warning overrides are manifest-audited.
- **Remaining limitation:** a valid override still represents human risk acceptance and must be visible in the package.

### IMP-003 - Canonical production pipeline

- **Verified evidence:** `core/pipeline` registers media products but rejects real mode; production Audio/Visuals/Render exists in browser application services.
- **Root cause:** the legacy CLI pipeline and later browser workflow evolved as separate product graphs.
- **Affected files:** `core/pipeline/**`, CLI commands, `ui/backend/**`, application generation/render/export services, contract tests.
- **Chosen design:** browser application graph becomes canonical; CLI and API are thin adapters over versioned application commands; mock behavior is provider injection, not a separate product.
- **Migration impact:** old CLI names receive deprecation messages and documented replacements before removal.
- **Tests:** identical deterministic fixture through CLI/API, readiness/blocker/effective-spec equivalence, export manifest equivalence.
- **Documentation:** canonical pipeline architecture and CLI migration guide.
- **Status / commit:** CLOSED / `7ad79c3`, `d1dd756`.
- **Closing evidence:** schema-versioned production commands now drive CLI and
  HTTP generation, quality, render, and export adapters. The production snapshot
  exposes the canonical graph plus effective project/render specs. Generation
  jobs, render plans, manifests, and UI responses persist the same immutable
  spec hashes. Deterministic CLI/HTTP fixtures produce identical state and
  export-manifest data. Legacy mock `video/all` emits a bounded deprecation
  notice instead of representing real media qualification.
- **Remaining limitation:** compatibility wrappers may remain until the announced removal release.

### IMP-004 - Windows path strategy

- **Verified evidence:** calibrated long-root suite produced three quality-path failures at atomic publication; an extreme root also breaks pytest's own directories.
- **Root cause:** repeated semantic directory names, long revision/report names, and deep test paths consume the Windows path budget.
- **Affected files:** storage path helpers, revision/report/job/render/export stores, atomic publisher, migration and restore code.
- **Chosen design:** central `PathBudget`, `ShortIdAllocator`, `PathDiagnostics`, short atomic siblings, metadata display names, conservative fail-fast budgeting, and journaled opt-in migration.
- **Migration impact:** existing projects remain readable; new paths use short IDs; no silent rename of real project directories.
- **Tests:** 120-320 character matrices through purpose-built roots, Unicode and spaces, revision/quality/render/export/backup/restore, interrupted migration.
- **Documentation:** storage policy, migration runbook, troubleshooting.
- **Status / commit:** CLOSED / `f11bbb7`.
- **Closing evidence:** short sibling publication, native Windows long-path
  operations, compact quality-report paths, legacy reads, and Doctor path
  diagnostics are implemented. The three calibrated failures now pass, and the
  complete suite passes from the longer calibrated root with 627 passed and
  three skipped.
- **Remaining limitation:** external tools and OS policies may impose lower limits; diagnostics must report them.

### IMP-005 - Backend workflow truth

- **Verified evidence:** an empty project displays Sources/Audio/Visuals/Render/History/Export as `GENERATED`; Render itself reports `BLOCKED`.
- **Root cause:** `ui/static/js/state.js` assigns status labels independently of backend artifact/readiness truth.
- **Affected files:** backend workspace/readiness services, API DTOs, frontend state/selectors/views, browser tests.
- **Chosen design:** versioned backend stage state machine with `NOT_STARTED`, `IN_PROGRESS`, `BLOCKED`, `READY`, `STALE`, `FAILED`; frontend renders returned state only.
- **Migration impact:** labels change; no stored artifact migration is required.
- **Tests:** empty, partial, stale, failed, approved, blocked render, completed export, reload and two-tab conflict.
- **Documentation:** UX workflow and state contract.
- **Status / commit:** CLOSED / `5694002`, `4f47eef`.
- **Closing evidence:** schema-versioned Project, Research, Write, Review,
  Produce, Render, and Deliver states are derived from persisted artifacts,
  approvals, staleness, jobs, validation, readiness, and exports. Production
  and jobs responses carry the same workflow object, and the frontend renders
  it without local positive-state defaults. Empty, partial, stale, failed,
  approved, validated-render, and completed-export fixtures pass.
- **Remaining limitation:** detailed artifact state remains available in advanced views.

### IMP-006 - Storage and retention

- **Verified evidence:** `output` contains 3,266 files and 1,465,744,022 bytes; no complete class-based retention/cleanup contract is exposed.
- **Root cause:** each subsystem owns files but no central inventory, eligibility, quota, pin, or active-job policy exists.
- **Affected files:** operator/storage services, jobs, render/export/backup stores, workspace API, settings.
- **Chosen design:** classified inventory, policy preview, dry run, explicit cleanup, audit log, pin/active/latest-export protection, free-space preflight, compact failure bundle, isolated restore rehearsal.
- **Migration impact:** default policy is non-destructive until previewed; existing files are classified without immediate deletion.
- **Tests:** dry run, pinned/active/latest preservation, expiry, idempotency, containment, low/full disk, interrupted cleanup and restore rehearsal.
- **Documentation:** `QUALITY_BUILD_RELIABILITY.md` and operator recovery guide.
- **Status / commit:** CLOSED / `f11bbb7`, `e87ab17`.
- **Closing evidence:** the classified inventory protects project data,
  current/history output, exports, backups, pins, active jobs, and active
  renders. Persisted 24-hour previews require exact confirmation; cleanup
  rechecks changed/protected files and appends an audit record. Free-space
  preflight and isolated backup rehearsal have regression coverage.
- **Remaining limitation:** real user cleanup requires explicit operator action until policy confidence is proven.

### IMP-007 - Streaming upload

- **Verified evidence:** the request handler permits 500 MB and performs a full `rfile.read(length)`.
- **Root cause:** binary upload reused small JSON request handling rather than a bounded ingest service.
- **Affected files:** HTTP handler/workspace API, manual asset service, temporary storage and media validators.
- **Chosen design:** chunked temporary ingest with rolling SHA-256, quota and length enforcement, signature sniffing, validation, cancellation, atomic publish and failure cleanup.
- **Migration impact:** API response gains hash/deduplication metadata; accepted file types are validated more strictly.
- **Tests:** synthetic 500 MB stream with peak memory budget, disconnect, mismatch, over-limit, signature, duplicate, low disk, traversal and atomic publish.
- **Documentation:** upload limits and recovery behavior.
- **Status / commit:** CLOSED / `f11bbb7`, `e87ab17`.
- **Closing evidence:** the HTTP path stages exact-length request bodies in 64
  KiB chunks with a rolling SHA-256, disk reserve, signature prefix, atomic
  publication, duplicate metadata, and cleanup on success, validation failure,
  and disconnect. Bounded-stream tests prove that the handler no longer uses a
  whole-body 500 MB read.
- **Remaining limitation:** browser/client upload progress depends on transport-level reporting.

### IMP-008 - Bounded job scheduler

- **Verified evidence:** request threads and generation jobs lack a shared queue/resource budget; render has only a local executor limit.
- **Root cause:** subsystem-specific asynchronous execution was added incrementally.
- **Affected files:** generation job service/store, render executor, export/backup tasks, API and settings.
- **Chosen design:** one persisted scheduler with resource classes, worker/queue limits, leases, backpressure, retry/cost budgets, cancellation, restart recovery and deterministic states.
- **Migration impact:** queued legacy jobs are normalized or failed with actionable recovery; no duplicate execution.
- **Tests:** worker and provider limits, queue overflow, single render, cancel/restart/retry budget, duplicate prevention and cleanup protection.
- **Documentation:** scheduler operations and recovery.
- **Status / commit:** CLOSED / `e87ab17`.
- **Closing evidence:** generation and render use one workspace scheduler with
  global running/queue bounds and provider, I/O, CPU, and single-render pools.
  Queue overflow is actionable, duplicate active IDs are rejected, queued
  cancellation releases capacity, and the jobs API exposes resource state.
- **Remaining limitation:** hard process termination can only be recovered at persisted stage boundaries.

### IMP-009 - Local versus remote providers

- **Verified evidence:** the text provider called `local_http` accepts a remote HTTPS endpoint while visual local HTTP is loopback-only.
- **Root cause:** endpoint validation checks syntax but not provider privacy semantics.
- **Affected files:** text provider config/domain, local adapter, settings UI/API, support bundle.
- **Chosen design:** explicit `LOCAL_HTTP` and `REMOTE_HTTP` types; loopback validation for local; hostname preview, privacy warning and persisted consent for remote.
- **Migration impact:** legacy non-loopback `local_http` configuration becomes blocked until explicitly migrated to remote mode.
- **Tests:** localhost/IP/IPv6, remote rejection, consent, hostname confusion, redirects, proxy and redaction.
- **Documentation:** provider privacy and migration guide.
- **Status / commit:** CLOSED / `eb1e172`, `b1293d5`.
- **Closing evidence:** `local_http` now accepts only loopback endpoints and
  `remote_http` accepts only public HTTPS with consent bound to the canonical
  hostname. Runtime resolution rejects addresses outside the selected scope,
  environment proxies are disabled, and redirects plus final URLs are
  revalidated. Settings and project APIs expose privacy truth. Legacy remote
  `local_http` values remain readable only for an explicit, blocked migration
  to `remote_http`; consent is never inferred. Localhost, IPv4/IPv6, remote
  rejection, hostname confusion, DNS, redirect, proxy, redaction, and migration
  regressions pass.
- **Remaining limitation:** application checks do not replace host firewall,
  resolver, or operating-system integrity; a compromised local account or
  network stack remains inside the machine threat boundary.

### IMP-010 - Responsive and accessible UI

- **Verified evidence:** Doctor width is 424 pixels at a 390-pixel viewport; workspace topbar/nav overflow internally; 21 of 23 workspace controls are below 44x44.
- **Root cause:** fixed/dense desktop layout, horizontal stage navigation, and 34-pixel controls.
- **Affected files:** `ui/static/css/styles.css`, UI markup/views, accessibility state, browser tests.
- **Chosen design:** responsive seven-stage navigation, minimum 44x44 primary targets, visible focus, keyboard flow, labels/live regions, non-color status and scoped destructive previews.
- **Migration impact:** visual layout and navigation change; route/artifact semantics remain stable.
- **Tests:** 390x844, 768x1024, 1280x720, 1920x1080 screenshots; overflow, target size, keyboard, focus and accessible-name checks.
- **Documentation:** guided workflow and accessibility notes.
- **Status / commit:** CLOSED / `4f47eef`.
- **Closing evidence:** in-app browser checks at 390x844, 768x1024,
  1280x720, and 1920x1080 show no document overflow and no visible control
  below 44x44. Mobile stage scrolling is contained, long diagnostic paths
  wrap, accessible stage names include state, the live region is present, and
  keyboard focus has a visible 3-pixel outline. No console warning or error was
  observed.
- **Remaining limitation:** five human usability sessions require participants and cannot be fabricated by automation.

### IMP-011 - Provider qualification

- **Verified evidence:** no current authorized OpenAI, ElevenLabs, or real visual qualification evidence exists; local Ollama was unavailable during audit.
- **Root cause:** unit adapter tests exist but qualification state, cost cap and saved canary evidence are not first-class.
- **Affected files:** provider adapters, qualification service/store, settings UI/API, release evidence.
- **Chosen design:** fake fault matrix plus explicit status lifecycle; live canary requires user authorization, credentials and cost cap.
- **Migration impact:** existing configured providers start as `NOT_TESTED`, never `QUALIFIED`.
- **Tests:** fake 401/403/404/429/5xx/timeout/truncation/schema/content-type/cancel; no unapproved live calls.
- **Documentation:** provider qualification procedure and evidence schema.
- **Status / commit:** CLOSED / `eb1e172`.
- **Closing evidence:** qualification evidence is schema-versioned and bound to
  a configuration fingerprint with `NOT_CONFIGURED`, `NOT_TESTED`, `STALE`,
  `EXPIRED`, `FAILED`, `CANCELLED`, and `QUALIFIED` states. Mock qualification
  is deterministic and offline. The complete fake transport matrix for 401,
  403, 404, 429, selected 5xx, timeout, truncation, invalid schema, wrong
  content type, and cancellation passes. Live execution requires the exact
  authorization phrase, configured credentials, and a positive cost cap no
  greater than USD 10; it is never automatic.
- **Remaining limitation:** no live runner is exposed by the current browser
  build and no live authorization or credentials were supplied. Real providers
  therefore honestly remain `NOT_CONFIGURED` or `NOT_TESTED`; no paid provider
  qualification is claimed.

### IMP-012 - Secret storage

- **Verified evidence:** API keys are stored as plaintext JSON in application data.
- **Root cause:** configuration persistence predates a platform secret-store abstraction.
- **Affected files:** operator settings/store, provider factories, backup/export/support/log redaction, UI.
- **Chosen design:** `SecretStore` port with a Windows current-user DPAPI
  implementation and warned, consented portable fallback; frontend sees
  metadata only.
- **Migration impact:** atomic one-way replacement of legacy plaintext values,
  with migration metadata but no plaintext backup.
- **Tests:** migration, wrong-user decryption, unavailable store, update/delete, and leak scans across all artifact types.
- **Documentation:** security model and secret recovery.
- **Status / commit:** CLOSED / `eb1e172`.
- **Closing evidence:** provider adapters read through the `SecretStore` port;
  browser and API responses expose metadata only. Windows persistence uses
  current-user DPAPI ciphertext with atomic one-way migration from legacy
  plaintext JSON and no plaintext backup. Update, explicit delete, corrupt or
  wrong-user failure, migration, and cross-artifact leak scans pass. The
  non-Windows portable fallback requires explicit consent, warns that it is not
  encrypted, and requests mode `0600`.
- **Remaining limitation:** the portable fallback is plaintext. DPAPI does not
  protect against code running as the logged-in Windows user, an unlocked
  session, or process-memory inspection.

### IMP-013 - Maximum video duration

- **Verified evidence:** `video.max_duration_sec` is validated and displayed but not enforced by render or export.
- **Root cause:** configuration validation is disconnected from the effective render specification.
- **Affected files:** config models, render planning/workflow, readiness/export and UI.
- **Chosen design:** enforce the limit in validation, immutable render spec, job start and export readiness.
- **Migration impact:** old configurations retain their value; over-limit plans become blocked with remediation.
- **Tests:** below/equal/above limit, stale UI, old config and explicit override if supported.
- **Documentation:** video limits and effective spec.
- **Status / commit:** CLOSED / `c80b5c6`.
- **Closing evidence:** render planning rejects computed duration above the
  configured maximum, equality remains valid, and export independently emits
  `render.duration_limit` for an over-limit validated render. Plan and readiness
  regressions pass in both complete suite gates.
- **Remaining limitation:** externally imported video policy needs a documented exception decision.

### IMP-014 - FFmpeg discovery

- **Verified evidence:** 12 real tests pass with explicit paths, while two skip in the normal suite and Doctor reports unavailable in an isolated runtime.
- **Root cause:** settings, environment, application-local tools and test discovery use different resolution logic.
- **Affected files:** Doctor/environment service, render/tool runner, CLI, tests and release scripts.
- **Chosen design:** central resolver with explicit precedence and bounded smoke probe for both ffmpeg and ffprobe.
- **Migration impact:** existing explicit settings remain highest priority; invalid binaries produce actionable diagnostics.
- **Tests:** explicit/app-local/PATH/missing/wrong/timeout/unsupported/missing-ffprobe/release-package.
- **Documentation:** resolver order and installation remediation.
- **Status / commit:** CLOSED / `e87ab17`.
- **Closing evidence:** Doctor and every media workflow use one resolver with
  explicit, environment, application-local, and `PATH` precedence plus bounded
  `-version` probes for a coherent pair. Twelve real FFmpeg tests execute without
  explicit environment paths; missing, invalid, and timeout cases are covered.
- **Remaining limitation:** bundled binary licensing and offline distribution remain Phase 7 decisions.

### IMP-015 - API performance

- **Verified evidence:** audit `/api/projects` median 215.63 ms and p95 518.85 ms for a small response; workspace median about 173-199 ms.
- **Root cause:** unprofiled filesystem/config/revision aggregation and potentially repeated scans.
- **Affected files:** project listing, workspace aggregation, registry/config stores, API response models.
- **Chosen design:** profile first, then bounded summaries, pagination and revision-ID invalidation without loading full revision contents.
- **Migration impact:** list responses may gain pagination metadata while preserving compatibility defaults.
- **Tests:** 100 projects, 100 scenes, 1,000 revisions, 500 assets and response-size/p95 budgets.
- **Documentation:** API performance budgets and profiling evidence.
- **Status / commit:** CLOSED / `1dc59ee`, `c28600f`, `84776fa`.
- **Closing evidence:** The 100-project fixture enforces p95 below 150 ms
  without building empty-project workspaces. The 100-scene workspace with at
  least 1,000 revisions enforces p95 below 250 ms and a two-megabyte response
  ceiling. Prompt, outline, artifact, and asset histories expose cursor
  pagination capped at 100 records. A 100-scene one-hour render plan and
  streamed 128 MiB export/backup fixture pass. Revision list caching
  invalidates on revision-ID changes without loading immutable JSON records on
  every summary request.
- **Remaining limitation:** antivirus and host filesystem variance must be reported separately from application time.

### IMP-016 - Adaptive polling

- **Verified evidence:** frontend polls jobs every second indefinitely, including idle and hidden states.
- **Root cause:** a fixed interval was used as the simplest initial job refresh strategy.
- **Affected files:** frontend app/state/jobs modules and browser tests.
- **Chosen design:** visible active ~1 second with jitter; visible idle 5-15 seconds; hidden paused/slow; failure backoff and immediate user-action refresh.
- **Migration impact:** no persisted data change.
- **Tests:** hidden request count, idle budget, active responsiveness, visibility resume, restart and multiple tabs.
- **Documentation:** UI runtime behavior.
- **Status / commit:** CLOSED / `4f47eef`.
- **Closing evidence:** recursive timeout polling uses 1.5-second active,
  15-second visible-idle, and 60-second hidden budgets. Failure backoff is
  capped at 60 seconds, visibility resume refreshes immediately, and contract
  tests prohibit fixed-interval polling.
- **Remaining limitation:** SSE/WebSocket remains optional and will not be added unless simpler than polling.

### IMP-017 - Visual event quality

- **Verified evidence:** first-video assets remain on screen approximately 19.678-32.653 seconds and are predominantly similar text/diagram cards.
- **Root cause:** visual planning is scene-level rather than beat-level and lacks cadence/diversity metrics.
- **Affected files:** visual domain/planning/workflow, thumbnails, quality reports and UI.
- **Chosen design:** beat-level visual intents, 5-10 second target cadence, transparent diversity/static/duplicate/safe-area/crop metrics, 2-3 title/thumbnail hypotheses and human review.
- **Migration impact:** existing visual manifests remain valid but lack new planning metrics; no claim of retroactive creative improvement.
- **Tests:** cadence, type diversity, duplicate sequences, safe areas, crop compatibility and human-rubric fixtures.
- **Documentation:** creative and visual review workflow.
- **Status / commit:** CLOSED / `f128a80`, `8b1af99`, `a771200`, `ddf60b5`.
- **Closing evidence:** Story planning provides 12-18 beats for the 8-10 minute
  fixture, the editorial report discloses all 14 dimensions and requires a
  revision-bound manual checklist, and viewer-facing media removes source
  anchors while preserving provenance. Beat-level visual planning enforces a
  5-10 second average target, discloses diversity components, and leaves
  perceptual duplicates, crop, and safe-area judgment unmeasured until assets
  exist. Three title/thumbnail hypotheses require a promise-alignment review.
  Read-only first-video analysis proposes 12 beats and 64 events at 7.5-second
  average cadence versus the existing 25.5294-second average hold; no improved
  render is claimed.
- **Remaining limitation:** objective media metrics cannot determine subjective artistic quality.

### IMP-018 - Locale-aware content quality

- **Verified evidence:** hook/CTA/conclusion/transition rules are English-oriented; a question mark or number can create a false hook.
- **Root cause:** a single regex set is used without language routing or explicit quality dimensions.
- **Affected files:** content quality analyzer/domain/report/UI/tests.
- **Chosen design:** versioned `en`, `ru`, and `uk` rule packs; language detection/fallback; transparent metrics for hook, promise, transition, payoff, CTA, repetition, load, duration and source coverage.
- **Migration impact:** old reports are stale and cannot satisfy new export readiness.
- **Tests:** Russian non-hook question and hook without question mark, Russian conclusion/CTA, Ukrainian transition, English regression, mixed language, number false positive and fallback.
- **Documentation:** locale rule packs and editorial interpretation.
- **Status / commit:** CLOSED / `e69afa1`.
- **Closing evidence:** 10 locale-rule tests pass for English, Russian,
  Ukrainian, mixed language, fallback, and false question/number hooks. Analyzer
  version 2 is revision/hash-bound and required by export readiness.
- **Remaining limitation:** rule packs remain heuristics and require editorial approval.

### IMP-019 - Windows delivery model

- **Verified evidence:** current ZIP is a reproducible source bootstrap that requires Python, network package installation and external FFmpeg.
- **Root cause:** package naming and operator material do not consistently distinguish bootstrap from offline bundle expectations.
- **Affected files:** release manifest/scripts/docs, installer/update/troubleshooting and package tests.
- **Chosen design:** write an ADR and select exactly one next-RC model; current evidence favors an explicitly named source bootstrap unless offline dependencies are deliberately bundled and licensed.
- **Migration impact:** package name, preflight and support boundary may change; user data is preserved.
- **Tests:** clean root install/update/restore, offline failure messaging and package verification.
- **Documentation:** ADR, installation, update, support and rollback.
- **Status / commit:** CLOSED / `d353a8d`, `a159fc1`, `3c808cb`, `3614d29`.
- **Closing evidence:** ADR-001 selects only `windows-source-bootstrap` and
  records that Python, wheels, FFmpeg, and ffprobe are not embedded. Package
  naming, `release.json`, installer preflight, dependency-lock checksum,
  offline failure text, support boundary, and deterministic manifest agree.
  The archive verifier checks its sibling SHA-256, one safe root, delivery
  contract, source revision, exact member set, sizes, and per-file hashes. Two
  builds of one clean revision were byte-identical. A fresh same-host isolated
  root installed exact dependencies, migrated, passed Doctor and first launch,
  completed checksum-verified backup/restore, ran real FFmpeg without skips,
  completed the golden export, and passed 732 tests with three explicit opt-in
  provider skips. The exact clean-Windows script is
  `scripts/qualify_windows_source_bootstrap.ps1`.
- **Remaining limitation:** a separate clean Windows VM was not available and
  is explicitly `UNVERIFIED`; the same-host isolated-root result is not
  represented as a clean-machine pass. Offline installation remains unsupported.

### IMP-020 - English-only repository

- **Verified evidence:** 12 tracked text files contain 30,503 Cyrillic characters; README contains a mixed-script typo.
- **Root cause:** release and historical verification documents were authored in Russian without a repository policy checker.
- **Affected files:** listed baseline documents, README, changelog, CI/test policy.
- **Chosen design:** translate permanent technical content; Unicode-script checker with explicit file/reason allowlist for audit reports and i18n fixtures; filename and confusable checks.
- **Migration impact:** documentation-only; localized fixtures remain.
- **Tests:** allowed fixture/report, forbidden script, mixed confusable, filename and actionable line/column diagnostics.
- **Documentation:** language policy and allowlist governance.
- **Status / commit:** CLOSED / `df8545a`, `2e722ce`, `21872b2`.
- **Closing evidence:** ten permanent release and historical documents were
  translated and corrected. The repository-language gate scans tracked source
  or a release manifest, filenames, non-Latin Unicode letters, mixed-script
  tokens, UTF-8 validity, and actionable line/column/codepoint diagnostics.
  Every allowlist prefix has a nonempty reason. The current gate checks 490
  permanent text files and skips only eight existing localized audit artifacts;
  seven policy tests pass, including release-archive fallback.
- **Remaining limitation:** user-facing audit reports remain intentionally
  localized under three narrowly reasoned `audit_reports` prefixes.

### IMP-021 - Guided first run

- **Verified evidence:** direct UI on uninitialized app data reports `MIGRATION_REQUIRED`; a manual migrate produced a compatible isolated runtime.
- **Root cause:** installed scripts perform migration, while direct developer/UI startup does not guide the same operation.
- **Affected files:** release/diagnostics service, UI Doctor/onboarding, startup documentation and tests.
- **Chosen design:** detect uninitialized state, preview scope, offer safe migration/backup, show failure remediation and continue to app.
- **Migration impact:** existing compatible runtimes are unchanged; migration remains explicit and journaled.
- **Tests:** empty, old, current, newer/unsupported, failure and retry states.
- **Documentation:** one canonical startup flow for installed and developer modes.
- **Status / commit:** CLOSED / `4f47eef`.
- **Closing evidence:** Doctor guides schema, settings, and project setup in
  order. Migration requires exact `MIGRATE` confirmation, performs an automatic
  verified all-project backup when projects exist, is idempotent for a current
  schema, and leaves unsupported future schemas fail-closed. The flow was
  verified in an isolated browser runtime.
- **Remaining limitation:** unsupported future schema must remain fail-closed.

### IMP-022 - Versioned pricing

- **Verified evidence:** OpenAI price values are hard-coded without effective or verified dates.
- **Root cause:** cost estimation metadata is embedded in adapter code.
- **Affected files:** provider adapters/config, cost models, settings UI, release evidence.
- **Chosen design:** versioned provider/model/unit/currency entries with source, effective and last-verified dates; unknown/expired state; estimate separate from actual usage.
- **Migration impact:** missing or expired prices display `UNKNOWN` and require acknowledgement rather than a false estimate.
- **Tests:** current/expired/unknown, currency, provider usage and catalog migration.
- **Documentation:** pricing provenance and acknowledgement behavior.
- **Status / commit:** CLOSED / `eb1e172`.
- **Closing evidence:** catalog `2026-08-01.1` records provider, model, unit,
  USD price, unit size, effective date, last-verified date, expiry date, and
  official HTTPS source. OpenAI and ElevenLabs responses persist structured
  estimate provenance separately from actual usage. Current, future,
  expired, unknown, missing-unit, currency, and provider integration tests
  pass. `UNKNOWN` and `EXPIRED` return no amount and require acknowledgement.
- **Remaining limitation:** catalog freshness requires operational maintenance;
  an estimate is not billing data and must not be trusted after its verification
  window.

### IMP-023 - Seven-stage information architecture

- **Verified evidence:** workspace exposes 15 flat tabs and a 1,056-pixel mobile navigation rail.
- **Root cause:** internal artifact types map directly to top-level navigation.
- **Affected files:** frontend views/state/styles, backend stage contract, browser docs/tests.
- **Chosen design:** Project, Research, Write, Review, Produce, Render, Deliver with progressive disclosure, next action, blockers and completion criteria.
- **Migration impact:** bookmarked client-side stage names need compatibility mapping; API routes remain available.
- **Tests:** novice happy path, advanced access, stage routing, responsive screenshots and state truth.
- **Documentation:** guided production workflow.
- **Status / commit:** CLOSED / `5694002`, `4f47eef`.
- **Closing evidence:** the 15 technical views remain compatible but are
  progressively disclosed beneath seven backend-defined production stages.
  Mobile and desktop browser checks verify stage routing, advanced Write
  access, accessible stage/state names, truthful blockers, and contained
  navigation overflow.
- **Remaining limitation:** five recorded human usability sessions require external participants.

### IMP-024 - Tk UI deprecation

- **Verified evidence:** Tk and browser layers both contain command builders/runners and separate maintenance surfaces.
- **Root cause:** browser UI was added while legacy UI remained supported.
- **Affected files:** `ui/core`, `ui/views`, `ui/widgets`, browser backend, CLI/UI docs and tests.
- **Chosen design:** verify dynamic use and browser parity, announce deprecation version/date, block new Tk features, provide migration; remove only in a later separate commit if conditions pass.
- **Migration impact:** legacy users receive a documented browser replacement and transition window.
- **Tests:** browser parity and deprecation output.
- **Documentation:** deprecation and migration note.
- **Status / commit:** CLOSED / `d1dd756`.
- **Closing evidence:** the Tk graph was verified as reachable only through its
  own legacy entry point and tests. It remains functional, prints a migration
  notice, and has a not-before 2026-12-01 / 1.2.0 removal window. Daily browser
  replacements and advanced CLI fallbacks are mapped; no supported capability
  is accessible only through Tk.
- **Remaining limitation:** legacy compatibility may remain until the removal release.

### IMP-025 - Dead code and stubs

- **Verified evidence:** no-op OpenAI client, progress/topic reader candidates, duplicate helpers and zero-static-import modules were identified.
- **Root cause:** earlier pipeline layers and replacements left uncertain dynamic-use candidates.
- **Affected files:** candidates under application/infrastructure/UI plus registries, scripts, package entries and docs.
- **Chosen design:** classify every candidate as KEEP, DOCUMENT, MOVE_TO_TEST_FIXTURE, DEPRECATE or REMOVE after static and dynamic inspection.
- **Migration impact:** removals require a replacement and separate commit; dynamic contracts remain protected.
- **Tests:** import/registry/entry-point and replacement regressions.
- **Documentation:** architecture inventory and deprecation record.
- **Status / commit:** CLOSED / `99c0407`.
- **Closing evidence:** static imports, registries, scripts, entry points, tests,
  and browser/Tk graphs were audited. The no-op OpenAI client, unused progress
  tracker, and unused topic reader were removed in a separate commit. Registry
  media adapters, the compatibility topics reader, Tk graph, and active exception
  types were explicitly retained and protected by regression tests.
- **Remaining limitation:** zero static imports alone never authorize removal.

## Phase Closure Summary

| Phase | Issues | Status | Gate commit |
|---|---|---|---|
| 0 - Baseline | All initialized | COMPLETE | `00d3b27` |
| 1 - Accuracy | IMP-001, IMP-002, IMP-018 | COMPLETE | `e69afa1`, `4af594a`, documentation gate commit |
| 2 - Reliability | IMP-004, IMP-006, IMP-007, IMP-008, IMP-013, IMP-014 | COMPLETE | `f11bbb7`, `e87ab17`, `c80b5c6`, documentation gate commit |
| 3 - Canonical pipeline | IMP-003, IMP-024, IMP-025 | COMPLETE | `7ad79c3`, `d1dd756`, `99c0407`, documentation gate commit |
| 4 - UX truth | IMP-005, IMP-010, IMP-016, IMP-021, IMP-023 | COMPLETE | `5694002`, `4f47eef`, documentation gate commit |
| 5 - Providers | IMP-009, IMP-011, IMP-012, IMP-022 | COMPLETE | `eb1e172`, `b1293d5`, documentation gate commit |
| 6 - Quality and scale | IMP-015, IMP-017 | COMPLETE | `1dc59ee`, `f128a80`, `8b1af99`, `a771200`, `ddf60b5`, `c28600f`, `466706b`, `84776fa`, documentation gate commit |
| 7 - Release | IMP-019, IMP-020 and final Go gates | COMPLETE | `d353a8d`, `a159fc1`, `df8545a`, `2e722ce`, `ef0d9f4`, `3c808cb`, `8834dfe`, `21872b2`, `3614d29`, `997a90a`, `ad97050`, documentation gate commit |
