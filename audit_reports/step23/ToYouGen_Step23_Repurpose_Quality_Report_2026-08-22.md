# ToYouGen Step 23 Repurpose Quality Report

Qualification date: 2026-08-22  
Branch: `Development-step-23-repurpose-quality-ux-hardening`  
Decision: **Qualified for local release with documented limitations**

## Audited identity and independent baseline

| Item | Result |
| --- | --- |
| Audited Step 22 HEAD | `a3fd47b5513651d204af57b7d69e4664682a1627` |
| Step 23 baseline commit | `af087c3811e2d5326f5c4993385c2a6b1b97642c` |
| Final qualified implementation HEAD | `c8abb67ac8f2868409f4693c327c27e77764ef31` |
| Initial suite | `798 passed, 5 skipped in 59.96s` |
| Final suite | `813 passed, 5 skipped in 79.04s` |
| New executed cases | 15 |
| Push / merge / tag | NO |

The final implementation HEAD is the code/test commit qualified by the full suite. The
report-only commit that contains this document necessarily follows it and is shown in
the final handoff log.

The baseline was rerun independently; no Step 22 completion number was copied. See
[STEP23_BASELINE.md](STEP23_BASELINE.md).

## Outcome

Repurpose Studio now completes the local healthy-project route in eight primary user
actions: open Repurpose, analyze, create from a recommendation, preview, validate,
approve, export, and download. A manual edit adds one explicit Save action. The product
does not silently autosave: edited forms show Unsaved and guard navigation. This is one
persistence model, not a second competing autosave implementation.

Healthy, partial, research-heavy, old, stale, messy, minimal, English, Russian, and
large deterministic projects were exercised. The main workflow remained usable when
evidence, approved scripts, visuals, rights, or minimum recipe inputs were absent; the
UI displayed unavailable recommendations and actionable blockers instead of inventing
content.

## Findings and disposition

| Severity | Found | Fixed | Deferred | Open release blocker |
| --- | ---: | ---: | ---: | ---: |
| P0 | 0 | 0 | 0 | 0 |
| P1 | 19 | 19 | 0 | 0 |
| P2 | 28 | 27 | 1 | 0 |
| P3 | 0 | 0 | 0 | 0 |
| Total | 47 | 46 | 1 | 0 |

The complete evidence, expected behavior, regression, and disposition for every row are
in [STEP23_UX_FINDINGS.md](STEP23_UX_FINDINGS.md) and
[STEP23_TECHNICAL_FINDINGS.md](STEP23_TECHNICAL_FINDINGS.md). The complete ledger is:

- P1 UX fixed: UX-001 dirty/navigation loss, UX-002 incomplete RU localization,
  UX-003 misleading create gates, UX-004 unbounded knowledge UI, UX-005 unusable manual
  event/question input, UX-006 non-actionable validation, UX-017 cross-project state
  leakage, and UX-020 dirty state cleared before a failed action.
- P1 technical fixed: TECH-001 edited document copy ignored, TECH-002 silent text
  clipping, TECH-003 persisted design controls ignored, TECH-004 DPI/render geometry
  disagreement, TECH-005 whole-catalog false staleness, TECH-006 seller files in buyer
  ZIP, TECH-007 rebuild crash after removed knowledge, TECH-017 timestamp churn,
  TECH-018 collection-derived formats dropped, TECH-019 English fallback questions in
  Russian projects, and TECH-020 activity visuals bound but never rendered.
- P2 UX fixed: UX-007 historical controls looked editable, UX-008 opaque presets,
  UX-009 single-page preview, UX-010 contradictory health state, UX-011 opaque export
  history, UX-012 collections did not apply, UX-013 unrecognizable visual selection,
  UX-014 incomplete tour, UX-015 weak listing editor, UX-016 technical IDs and narrow
  overflow, UX-018 mobile library/editor order, UX-019 ambiguous Russian download names,
  and UX-022 no lightweight restore of generated slot text.
- P2 technical fixed: TECH-008 hashed knowledge ordering, TECH-009 25-product N+1
  context loads, TECH-010 English activity headings, TECH-011 image-only PDFs,
  TECH-012 technical customer filenames, TECH-013 unvalidated collections,
  TECH-014 crop-none still cropped, TECH-015 fixed 2x2 grid, TECH-016 mislabeled listing
  preview, TECH-021 implicit/generic download endpoint, TECH-022 Cyrillic bundle folder
  collapse, TECH-023 missing Repurpose support diagnostics, TECH-024 unproven
  render/export failure atomicity, and TECH-025 eager full-resolution visual loading.
- Deferred P2: UX-021 product archive. No destructive delete was added. Immutable
  revisions and exports remain protected; a future archive flag needs an explicit domain
  and migration design.

## Bugs that threatened data or sellable output

No reproduced P0 corruption or security defect was found. The following P1 defects could
have produced incorrect customer files or misleading release state:

- edited guide/document copy was not the copy rendered;
- title/footer overflow could pass without a blocker;
- several visible design controls did not truthfully affect output;
- card DPI validation and physical render geometry could disagree;
- seller listing and preview files were included in the buyer ZIP;
- unrelated catalog changes could mark every product stale, while removed selected
  knowledge could crash rebuild;
- collection use could silently drop required card/preview formats;
- Russian fallback questions and activity headings could become English;
- activity products inherited visual rights blockers for images they never rendered;
- a failed action could hide the Unsaved warning even though edits remained.

All are fixed and covered by focused tests. Renderer and ZIP publication failures were
injected: the approved source revision stayed unchanged and no partial render/export was
registered.

## Architecture and persistence

The Step 22 separation remains intact:

`HTTP/UI -> command adapter -> application services -> domain/store/renderer`

No browser-only product source of truth or new AI dependency was added. HTTP adapters
translate requests; product, freshness, validation, rendering, and export rules remain
in application/domain services. Knowledge/product revisions and immutable exports keep
their existing atomic storage model.

Manual browser restarts were performed after product copy, design/footer, listing,
collection, approval, render, and export work. The reopened project retained current and
historical revisions, the selected approved revision, collections, and export history.
The generic persistent job retry/cancel/reload/recovery suite also passed. A backup was
rehearsed, the isolated source/output/export and registry entry were removed, and the
same topic was restored with the exact product revision and export manifest.

## Knowledge and recommendation qualification

- Stable extraction keeps source/claim/scene/script/visual provenance and preserves
  ordering and unchanged timestamps.
- Search, knowledge type, review status, 50-item pages, range counts, and near-duplicate
  warnings were exercised on a 500-item catalog.
- Manual events require a date and manual questions require an answer.
- Recommendations share the same recipe availability rules as the Products view and
  expose localized structured reasons rather than invented confidence.
- An old project with no approved Step 22 evidence opened with 0/0/0/0 counts and honest
  unavailable recommendations; a minimal project with four facts, four events, four
  questions, and no visuals produced a mixed strong/good/unavailable set without a crash.

## UX changes

- Product health now summarizes not-checked, blocked, ready, approved, stale, and export
  state consistently.
- Historical revisions are visibly read-only; technical IDs moved under Details.
- Validation issues are localized, target a slot/field, and link to the relevant editor.
- Product content exposes restore-generated-text, ordering, original copy, visual
  preview, rights state, and explicit save/dirty behavior.
- Design presets have visual swatches and truthful bounded controls.
- Preview exposes friendly format labels, page count, previous/next navigation, and
  overflow state.
- Listing Studio edits all exported copy and shows title/summary/tag counters plus
  duplicate-tag feedback.
- Collections apply template, footer, and compatible output defaults.
- Export history distinguishes customer ZIP from marketplace package, shows customer
  contents and size, and provides both downloads.
- The resumable tour now covers all eight release stages.
- Global action execution disables the triggering control and exposes `aria-busy`, while
  backend optimistic concurrency still rejects stale writes.

## Rendering and print qualification

Renderer: `repurpose-pillow-fpdf/2`; export format: `repurpose-export/3` for new
exports; color space: sRGB; print target: 300 DPI; resolved Unicode font in inspected
manifests: Arial (`arial.ttf`, SHA-256
`b3658eadae55e682b5f69eb64c439c1ecc8f196c0bb8d4756d145d13bc86476a`).

Actual files opened and visually inspected:

| Product | Actual artifact | Qualification |
| --- | --- | --- |
| Russian Timeline Poster | A4/Letter PDF, preview PNG | 1 page; full title/body/footer; no crop or overflow |
| Russian Quiz and Answer Key | A4/Letter PDF, page 2 preview | 2 pages; questions and localized answer key visible |
| Russian Fact Card Set | A4/Letter PDF, 12 individual PNG cards | 3 PDF pages; individual card and overview page inspected |
| English Illustrated Mini Guide | A4/Letter PDF | 20 pages; full render, validation and export completed |
| Scale Fact Card Set | server preview | 36 slots; preview completed without overflow |

Pypdf inspection of A4 customer files found the exact A4 media box
595.3 x 841.9 pt. Letter files were 612 x 792 pt. The four inspected A4 files had
1, 2, 3, and 20 pages. Their text layers contained 732, 2,097, 2,155, and 2,193
characters respectively. Russian poster/quiz/cards contained 447/1,537/1,614 Cyrillic
characters and zero Unicode replacement characters. The PDF output is searchable and
extractable, but it is not claimed to be tagged PDF/UA.

Long title/body/footer cases, landscape orientation, density, accent/template tokens,
card columns, crop-none behavior, low-DPI gates, page geometry, hashes, and overflow
blockers have direct regression coverage.

## EN/RU qualification

The healthy Russian flow was completed through export and visually inspected in actual
PDF/PNG output. Recipe names, recommendation reasons, knowledge controls, design labels,
validation/remediation, activity headings, health summaries, listing/export text,
README, and tutorial copy were checked in Russian. The English healthy flow created and
previewed an Illustrated Mini Guide. EN/RU key parity and repository language policy
passed.

## ZIP and download inspection

Archives were extracted and their inventories inspected, not merely existence-checked.

- Individual buyer ZIP counts: Timeline Poster 3 entries, Quiz 3 entries, Fact Card Set
  15 entries.
- Buyer ZIPs contain only `customer_files/`; no listing, preview, internal manifest,
  path, secret, log, or source-document content is present.
- Marketplace packages contain listing text/JSON, print previews, and the customer ZIP;
  internal evidence remains local and outside the downloadable seller package.
- The new bundle buyer ZIP contains 22 entries in distinct
  `01_Quiz_and_Answer_Key`, `02_Timeline_Poster`, and `03_Fact_Card_Set` directories;
  its marketplace package contains 9 top-level seller/package entries.
- The pre-fix historical bundle export retained its original folder names, proving
  immutability. A new exporter-v3 bundle corrected names without rewriting history.
- Repeated downloads had stable SHA-256 hashes. Byte range download returned HTTP 206,
  exactly 100 requested bytes, and a valid Content-Range. Invalid package and missing
  export requests returned 400 and 404.
- Actual Content-Disposition names include `Learning_Pack_Bundle_Customer_Files.zip`
  and `Learning_Pack_Bundle_Etsy_Package.zip`.

## Stale and revision qualification

The sequence approved upstream A -> create -> validate -> approve -> export -> upstream
B was reproduced. Only products using changed selected knowledge/bindings became
Outdated; unrelated timeline/fact products remained current. A stale product could be
rebuilt even after selected knowledge disappeared, with localized rebuilt naming and no
raw exception. The pre-change export stayed byte-for-byte immutable.

Unchanged re-analysis no longer changes item timestamps. Editing a current revision
creates a new immutable revision; old revisions remain inspectable and read-only.

## Viewport and browser results

The in-app browser matrix covered 390, 430, 768, 1024, 1280, 1440, and 1920 px widths.
After the responsive fixes, Repurpose fields, visual cards, presets, slots, preview,
validation, listing, export, and bundle surfaces no longer produce their own horizontal
overflow. At widths up to 1080 px the selected editor is ordered before a 25-product
library. The inherited global shell header/stage rail can still scroll horizontally at
390 px; the Repurpose workspace remains usable.

Twenty-two deterministic screenshots are stored in [screenshots](screenshots), covering
stale/unfinished states, overview, knowledge, content, design, page-two preview, listing,
blocked/ready validation, export, bundle, 390/768/1920 responsive states, EN flow, old
project, and scale UI.

Keyboard/accessibility result is **partial, explicitly not hidden**. Browser accessibility
snapshots show semantic buttons, labels, navigation, status/live regions, native dialog
semantics, read-only/disabled controls, and global `:focus-visible` styles. Static
contracts for focus state, dialog labels, disabled/busy actions, and dirty guards pass.
The in-app automation key injector focused controls but did not dispatch Tab/Enter
activation reliably, so a complete physical-key route was not signed off. No assertion
of full keyboard qualification is made.

## Performance measurements from the real UI

Deterministic scale: 500 knowledge items, 25 products, a 36-card product, a 20-page
guide, and 100 visual identities referenced by the catalog. Only three concrete image
revisions were materialized; the 100-reference stress therefore qualifies catalog and
picker identity handling, not 100 decoded full-resolution bitmaps.

| Operation | Measurement |
| --- | ---: |
| Overview API | 567.6 ms; 24 KB |
| Knowledge first page API | 160.6 ms; 45 KB |
| Knowledge search API | 145.6 ms |
| 25-product list API | 282.3 ms; 16 KB |
| Cold Repurpose browser load | 3.453 s |
| Knowledge first page browser | 618 ms |
| Search/filter browser round trip | 2.311 s |
| Already-loaded 25-product tab switch | 17 ms |
| 36-card editor | 297 ms |
| 36-card preview job | 319 ms |
| 20-page guide preview job | 272 ms |
| Cold 20-page preview in browser | 3.241 s |
| 20-page full render | 9.319 s |
| Validation with current full render | 7.744 s |
| Export | 515 ms |

The product list now preloads catalog/context once instead of per product. Knowledge is
paged at 50 items. Selected visuals use bounded preview endpoints with lazy loading and
async decoding.

## Failure, recovery, security, and diagnostics

- Invalid IDs, traversal, malformed JSON, cross-project product access, stale optimistic
  writes, unsafe download names, and invalid archive package selectors fail closed.
- Renderer and ZIP writer exceptions leave the approved source and stored registrations
  unchanged.
- Trigger buttons are disabled while an action is pending; backend conflict tests prove
  stale duplicate writes cannot silently win.
- Real process restart persistence was tested. A forced operating-system kill in the
  middle of a Repurpose render was not manually performed; shared persistent job
  retry/cancel/reload/recovery tests and Repurpose-specific failure injection passed.
- Support bundle `support-20260822T225827Z-9306b2df.zip` was extracted. Its bounded
  Repurpose section contained product/revision/family/recipe/profile/export/validation,
  recent render and related job metadata. Product/source text, paths, and secrets were
  absent.
- Project backup rehearsal and destructive isolated restore preserved exact Repurpose
  product and export manifests.

## Migration, old projects, and regression

- Migration/idempotency/fail-closed tests passed. Repurpose remains additive schema-v1
  data; existing project outputs are not destructively rewritten.
- A pre-Step-22 project opened and analyzed without a crash or fake recommendations.
- Legacy Etsy plus existing mock asset regression: 23 passed.
- Complete mock first-video and legacy Etsy pipelines both passed.
- The full suite skipped the two real FFmpeg tests because FFmpeg/ffprobe are absent.
  Video workflow logic and mock end-to-end regression passed; real media integration was
  not requalified on this machine.

## Test evidence

| Gate | Result |
| --- | --- |
| Repurpose/API/security/browser target | 66 passed in 35.68 s |
| EN/RU, language, path, migration, render gates | 88 passed in 3.28 s |
| Legacy Etsy/video/assets | 23 passed in 2.51 s |
| Runtime/migration/operator | 22 passed in 1.97 s |
| Final repository suite | 813 passed, 5 skipped in 79.04 s |
| Python compile | Passed |
| JavaScript syntax | Passed |
| EN/RU key parity | Passed |
| Repository language policy | 536 files checked; passed |
| `git diff --check` | Passed |

The five final-suite skips are unchanged environment/opt-in checks:

1. paid ElevenLabs smoke test;
2. paid OpenAI smoke test;
3. real FFmpeg one-scene integration (FFmpeg/ffprobe unavailable);
4. real FFmpeg crossfade integration (FFmpeg/ffprobe unavailable);
5. opt-in local visual-provider smoke test.

The core local Repurpose route does not require any of them.

## Known limitations

1. Product archive is not implemented; no unsafe permanent delete was introduced.
2. Full physical-key browser navigation remains unqualified because the in-app key
   injector did not deliver Tab/Enter events reliably.
3. A manual process kill during a Repurpose render was not performed; failure injection
   and shared persistent-job recovery were used instead.
4. The scale catalog references 100 visual identities but materializes three actual
   images; 100-image decode/memory pressure remains a separate qualification.
5. The inherited global shell navigation can horizontally scroll at 390 px.
6. Etsy validation uses versioned offline profile `etsy-local-v1`; current marketplace
   policy must be checked before publishing.
7. PDFs have a Unicode extraction layer but are not claimed to be tagged PDF/UA, CMYK,
   bleed-certified press files, or legal/rights determinations.
8. Repurpose intentionally uses explicit Save, immutable revision history, and a
   restore-generated-text action rather than a general undo framework.

## Logical commits

1. `af087c3811e2d5326f5c4993385c2a6b1b97642c` — `docs(audit): baseline Step 23 repurpose quality review`
2. `637fb0d11ab6fc3e5753cbadc5bd6f4e71742dbc` — `fix(repurpose): close lifecycle and knowledge defects`
3. `e130fc1a4b311cc538c3120a171b83ea6317d1b5` — `fix(render): harden printable output and packaging`
4. `8c0cf9868ec87d9750609c9b1743467aa88168aa` — `feat(ui): streamline Repurpose review and export UX`
5. `c8abb67ac8f2868409f4693c327c27e77764ef31` — `test(repurpose): add hostile acceptance and scale coverage`
6. The report/documentation commit follows this list and is reported in the final Git
   handoff because a commit cannot embed its own SHA.

## Final conclusion

The original Step 22 claim was not accepted on trust. The implementation had substantive
architecture, but hostile use found real output, lifecycle, packaging, localization,
performance, and UX defects. With the P1 fixes, selected P2 fixes, real browser use,
actual PDF/PNG/ZIP inspection, restart/backup checks, imperfect-project behavior, and a
green full suite, a normal user can reliably turn a supported imperfect local ToYouGen
project into an understandable, validated, downloadable product without learning the
internal architecture. The limitations above define the remaining qualification edge.
