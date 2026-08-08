# Production Quality Build Handoff

Updated: 2026-08-08
Working branch: `Development-step-20-production-quality`
Audited starting revision: `0a17345152a993a4042013fe0c637e9f62ce961a`

## Current Phase

Phase 6 - Quality and scale is complete. The implementation commits are:

1. `1dc59ee` - bounded project summaries and repeatable 100-project profiling.
2. `f128a80` - explicit story promise, payoff, and beat-level planning.
3. `8b1af99` - transparent 14-dimension editorial rubric, source anchors, and
   revision-bound manual review.
4. `a771200` and `487fd80` - beat-level visual events, cadence and disclosed
   diversity metrics, plus normalized invalid-plan errors.
5. `ddf60b5` - title/thumbnail hypotheses and promise-alignment review.
6. `c28600f` - workspace revision caching and bounded history/asset pagination.
7. `466706b` - content-free cross-tab polling coordination.
8. `84776fa` - complete scale and resource regression fixtures.
9. `5e16db6` - prompt reset regression aligned with the versioned story default.

The next required work is Phase 7 - Release qualification and delivery:

1. IMP-019: select and document exactly one honest Windows delivery model,
   align package naming and preflight with that model, and qualify it from a
   clean isolated root.
2. IMP-020: translate permanent tracked technical content to English and add a
   Unicode-script CI policy with explicit reasons for localized audit reports
   and fixtures.
3. Complete provenance, clean-machine, support, rollback, and final release
   gates for version `1.0.0-rc.1` without publishing, tagging, or paid calls.

Do not create a final report until release qualification and the complete
offline suite pass. Do not send a live or paid provider request without
explicit user authorization.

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

## Phase 4 Evidence

- Implementation commits: `5694002` and `4f47eef`.
- The canonical production and jobs snapshots expose the same schema-versioned
  seven-stage workflow; the frontend contains no positive local status default.
- Empty, partial, stale, failed, approved, validated-render, and export state
  fixtures pass.
- Project, Research, Write, Review, Produce, Render, and Deliver progressively
  disclose all 15 compatible technical screens.
- Polling budgets are 1.5 seconds active, 15 seconds visible-idle, 60 seconds
  hidden, with failure backoff capped at 60 seconds.
- Guided first run verifies schema first, creates a verified all-project backup
  before migrating existing projects, requires exact confirmation, and leaves
  unsupported schemas fail-closed.
- In-app browser checks at 390x844, 768x1024, 1280x720, and 1920x1080 show no
  document overflow, no visible control under 44x44, a contained mobile stage
  rail, accessible status names, visible keyboard focus, and no console errors.
- Five human usability sessions were not performed; external participants are
  still required and automation is not represented as human evidence.
- Targeted impacted suite: `43 passed`.
- Full offline suite: `647 passed, 3 skipped` in 37.05 seconds.
- Python compile and JavaScript syntax checks pass.
- No paid provider request was sent.
- State, navigation, first-run, polling, responsive, and accessibility behavior
  are documented in `docs/WORKFLOW_UX_CONTRACT.md`.

## Phase 5 Evidence

- Implementation commits: `eb1e172` and `b1293d5`.
- `local_http` is loopback-only. `remote_http` is public HTTPS with explicit
  canonical-host consent. Runtime DNS results, redirects, and final URLs are
  scope-checked, and environment proxies are disabled.
- Legacy non-loopback `local_http` settings are readable only for migration;
  generation, Doctor readiness, and qualification stay blocked until the
  operator explicitly selects `remote_http` and records consent.
- Provider secrets use a `SecretStore` port. Windows stores current-user DPAPI
  ciphertext and atomically migrates plaintext JSON without a plaintext backup;
  UI/API surfaces expose metadata only. The warned non-Windows plaintext
  fallback requires explicit consent and requests mode `0600`.
- Qualification persists configuration-bound lifecycle evidence and never runs
  live automatically. The deterministic matrix covers 401, 403, 404, 429,
  selected 5xx, timeout, truncation, invalid schema, wrong content type, and
  cancellation. A live runner would require the exact phrase
  `AUTHORIZE LIVE PROVIDER TEST`, credentials, and a cost cap at most USD 10.
- Pricing catalog `2026-08-01.1` records dates and official source provenance
  for OpenAI and ElevenLabs entries. `UNKNOWN` and `EXPIRED` estimates expose
  no amount and require acknowledgement.
- Targeted endpoint, provider, secret, qualification, pricing, browser, and
  migration suites pass; the final documentation/ASCII/frontend contract suite
  passes with `8 passed`.
- Full offline suite with a workspace-local pytest base directory:
  `687 passed, 3 skipped` in 46.75 seconds. The first attempt using pytest's
  default system temp directory was blocked by sandbox permissions before test
  setup; the identical suite passed with explicit `--basetemp`.
- Official price provenance was verified on 2026-08-01 against the OpenAI model
  comparison and ElevenLabs developer API pricing pages.
- No live or paid provider request was sent. No real-provider qualification is
  claimed; configured real providers remain honestly unqualified without
  explicit canary evidence.
- Security, migration, qualification, pricing, and limitations are documented
  in `docs/PROVIDER_SECURITY_AND_COSTS.md`.

## Phase 6 Evidence

- Story planning preserves legacy artifacts while adding audience, promise,
  causal spine, uncertainty, evidence progression, re-hooks, mini-payoffs,
  final payoff, callback, and versioned strategy presets.
- The 8-10 minute fixture produces 12-18 meaningful beats. Every beat binds its
  function, script range, visual intent, duration, evidence requirement, source
  IDs, and optional re-hook or payoff.
- The editorial rubric exposes exactly 14 dimensions with measured evidence,
  status, explanation, and remediation. Human-judgment dimensions cannot pass
  automatically; manual review is revision- and hash-bound.
- Source anchors remain available to editors and provenance while audio,
  visual prompts, render narration, and subtitles remove them from
  viewer-facing text.
- Visual-event planning targets 5-10 seconds, 100% planned beat coverage, and
  bounded branded-card use. Diversity is a disclosed structural formula;
  perceptual duplicates, subtitle safe areas, and crop compatibility remain
  unmeasured until concrete media exists.
- Three title/thumbnail hypotheses disclose promise basis, evidence boundary,
  and misleading risk and require a complete manual promise review.
- Representative local measurements were about 131 ms p95 for 100 projects and
  201 ms p95 for a 100-scene workspace with at least 1,000 revisions. Enforced
  budgets are below 150 ms and 250 ms respectively.
- Prompt, outline, artifact, and asset list routes expose cursor pagination with
  a maximum page size of 100. The scale suite also covers 500 assets, a
  100-scene one-hour render plan, and streamed 128 MiB export and backup work.
- Hidden tabs issue no polling request. Visible tabs coordinate through a
  content-free local lease; scheduler limits, cancellation acknowledgement,
  and disk reserve are regression-tested.
- Read-only first-video reanalysis found the old fact report incompatible: the
  current checker extracts five insufficient claims and flags suspicious
  coverage. Current content quality is blocked. The deterministic proposal has
  12 beats and 64 events at 7.5-second average cadence versus the existing
  25.5294-second average hold. The old render remains technically valid and no
  creative improvement is claimed.
- Full offline suite: `718 passed, 3 skipped` in 45.36 seconds after correcting
  one stale CLI expectation from `default_outline_v1` to the versioned
  `default_outline_v2` contract. Python compilation and JavaScript syntax pass.
- No live or paid provider request was sent. No production runtime artifact was
  modified.
- Creative workflow and read-only production evidence are documented in
  `docs/CREATIVE_QUALITY_WORKFLOW.md` and
  `docs/FIRST_VIDEO_QUALITY_REANALYSIS.md`.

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

Continue autonomously from Phase 7 using the imported audit and issue matrix.
Start with the Windows delivery ADR and select exactly one next-RC model. Make
package naming, dependencies, offline failure messages, support boundaries, and
rollback evidence match that decision. Then enforce the English-only tracked
content policy with a reasoned localization allowlist, qualify the release from
an isolated clean root, and complete final Go evidence without pushing,
tagging, publishing, or calling paid providers.
