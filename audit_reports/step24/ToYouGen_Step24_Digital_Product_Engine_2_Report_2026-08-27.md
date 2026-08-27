# ToYouGen Step 24 — Digital Product Engine 2.0 Qualification Report

- Date: 2026-08-27
- Result: **QUALIFIED FOR LOCAL USE WITH DOCUMENTED LIMITATIONS**
- Source branch: `Development-step-23-repurpose-quality-ux-hardening`
- Qualified source SHA: `0aeef1ebbd7445d1caa514149eff995b49611908`
- Delivery branch: `Development-step-24-digital-product-engine-2.0`
- Qualified implementation SHA before this report: `d47398e2b7da4935febd2a47eb25148b0fcd9567`
- Baseline: 813 passed, 5 skipped
- Final regression: 833 passed, 5 skipped, 1 environment warning

This report qualifies the local Digital Product Engine 2.0 implementation. It does not
claim live marketplace compatibility, legal clearance, sales performance, or remote
publication readiness.

## 1. Outcome

Step 24 converts Repurpose Studio from a small set of printable recipes into a typed,
versioned digital-product system. It adds:

- a 15-type Knowledge 2.0 model with relations, lifecycle, provenance, rights, and
  product-usage links;
- five version-2 flagship products while retaining historical version-1 readers;
- immutable master-bound variants and coherent product lines;
- explainable deterministic opportunity scoring that is explicitly not a sales claim;
- one shared composition document for preview and final rendering;
- nine-area Product Health with blocker precedence;
- Listing Studio 2.0 mockups and buyer manifests derived from actual rendered files;
- physically separated customer, listing, preview, and internal packages;
- a six-tab Product Workspace with tiered controls, EN/RU parity, responsive behavior,
  and a keyboard-operable guided tour;
- a deterministic, network-free QA fixture and additive architecture documentation.

Video production remains independent. No new Repurpose requirement blocks the existing
video pipeline.

## 2. Architecture and ownership

The production path remains layered:

`Product Workspace -> local HTTP adapter -> application service -> typed domain -> store/renderer`

| Component | Qualified responsibility |
| --- | --- |
| `DigitalProductEngineService` | v1 reconciliation, relations, variants, product lines, dependency graph, selective stale state |
| `RecommendationService` | opportunity dimensions, reasons, blockers, defaults, and rule version |
| `CompositionService` | immutable page/block decisions shared by preview and final render |
| `ProductHealthService` | Draft, Production, and Premium qualification across nine areas |
| `ListingStudioService` | buyer manifest and truthful listing mockups from staged artifacts |
| marketplace adapters | offline, versioned file/tag/title/package limits |
| `RepurposeStore` | contained, atomic, project-scoped source and derived records |
| workspace API/handler | thin command dispatch and contained immutable downloads |

Business rules are not implemented in HTTP routes or duplicated in JavaScript.

## 3. Persistence and migration

ADR-003 selects an additive sidecar at `repurpose/v1/engine/state.v2.json`. Existing
catalogs, product revisions, approvals, renders, exports, manifests, Etsy profiles, and
legacy producers remain authoritative and are never rewritten during migration.

Qualification covered:

- deterministic v1-to-v2 reconciliation and restart;
- exact master revision binding for every variant;
- immutable product-line effective-design snapshots;
- corruption and partial-write failures that fail explicitly rather than reset state;
- exact knowledge-to-product dependency edges;
- selective stale propagation when one upstream item changes;
- unchanged historical export bytes after upstream mutation;
- continued loading of historical recipe version 1.

Cross-language variants are intentionally rejected. A different content language needs
a separately translated and reviewed master product; metadata cannot pretend that the
master content was translated.

## 4. Flagship qualification

| Flagship | Qualified layout/output behavior |
| --- | --- |
| Fact / Knowledge Card Set | front-only, paired front/back, individual 300-DPI cards, master/title/chronological order |
| Timeline Poster | vertical, horizontal, and museum timeline; A4 and US Letter |
| Illustrated Mini Guide | cover plus balanced visual/content/source sections; truthful text-only fallback |
| Quiz + Worksheet Pack | quiz, exact answer key, matching prompts, and visible choice bank |
| Learning Bundle | exact approved member revisions/exports and bundle-level buyer/listing packaging |

Design System 2.0 qualifies Museum Archive, Documentary, Vintage Editorial, Modern
Reference, Academic Clean, and Illustrated Learning. Pairwise EN/RU/theme/format tests
exercise all flagship families without pretending to cover every Cartesian combination.

Preview and final output consume the same saved composition identity. Tests verify PDF
signatures, page counts, expected page geometry, text-layer presence, PNG dimensions,
300-DPI individual cards, deterministic ordering, exact answer keys, and preview/final
composition equality.

## 5. Product Health, rights, and marketplace truthfulness

Product Health reports content, factual/provenance, visual, layout, print, rights, buyer
experience, listing, and marketplace areas. Stable reason codes are persisted, localized,
and used by the UI to open the relevant editor. Any blocker wins over a numerical score.

The qualified flagship browser run reported 94/100: eight areas at 100 and one expected
marketplace warning at 50 because limits come from an offline profile. There were no
blockers. This warning is intentional and prevents the UI from presenting local limits
as live Etsy facts.

Rights are never inferred. Restricted rights block. Unknown manual rights require an
explicit persisted confirmation. The QA fixture confirms rights only for synthetic
images created by that fixture.

Listing metadata is validated at the server boundary. A browser attempt to save 14 tags
against the 13-tag local Etsy profile returned HTTP 400, preserved the entered field,
showed `invalid listing metadata: listing supports at most 13 tags`, and did not create a
new revision.

## 6. Buyer experience and package boundaries

Every qualified standalone export separates:

- `customer_files/` and `customer_download.zip` for buyer deliverables only;
- `listing/` for listing copy, buyer-experience metadata, and mockups;
- `previews/` for non-customer previews;
- `internal/` for product, provenance, validation, composition, render, and variant
  evidence;
- `marketplace_package.zip` for the buyer ZIP plus listing assets.

The buyer manifest derives file count, formats, page counts, printing information, and
digital-download notices from actual staged customer files. Listing mockups are derived
from actual rendered pages/member previews. Tests assert that listing, preview, and
internal paths cannot enter the buyer ZIP.

## 7. Reproducible offline fixture and artifact QA

The fixture command is:

```powershell
python scripts/create_step24_product_engine_fixture.py --runtime-root C:\absolute\disposable-runtime
```

It rejects relative roots, performs no network calls, refuses to silently replace a
partial fixture, and is restart-safe for a complete fixture.

The isolated qualification run created 34 knowledge items, 5 products, 5 immutable
exports, 1 card variant, 1 variant render, 1 product line, and 52 dependency edges.

| Artifact | Product ID | Export ID |
| --- | --- | --- |
| Fact cards | `product_step24_qa_0001` | `export_step24_qa_0006` |
| Timeline poster | `product_step24_qa_0007` | `export_step24_qa_0012` |
| Illustrated guide | `product_step24_qa_0013` | `export_step24_qa_0018` |
| Quiz + worksheets | `product_step24_qa_0019` | `export_step24_qa_0023` |
| Learning bundle | `bundle_step24_qa_0024` | `export_step24_qa_0027` |

Exact, full-resolution internal page PNGs used by the PDFs were visually inspected.
Observed and corrected issues included a clipped listing hero, a sparse guide cover,
missing matching-choice bank, untranslated RU product copy, and text overflow. The final
visual pass covered cards, timeline, guide, quiz/worksheets, answer key, bundle listing
mockups, A4/Letter, EN/RU, and text-only fallback.

Independent PDF rasterization was not available because Poppler/pypdf/pdfplumber were
not installed in the workspace. This is mitigated, but not hidden: the exact PNG layers
were inspected, while automated tests validated PDF signatures, dimensions, page counts,
text, and shared composition identity.

## 8. Browser and API qualification

The isolated local server was exercised in the in-app browser at 1280x720 and 390x844.
The browser path covered:

1. project and Repurpose Studio navigation;
2. recommendations and recipe catalog;
3. product library and immutable revision history;
4. duplication, long-title editing, save, reload, and persistence;
5. Design System selection and a Teacher / Modern Reference / US Letter variant;
6. Auto Compose, preview generation, and three-page navigation;
7. invalid listing save and clear server-side recovery behavior;
8. exact buyer/listing mockup information from an exported flagship;
9. nine-area Product Health;
10. immutable export history and separate buyer/marketplace download links;
11. EN/RU UI switching;
12. desktop/mobile overflow checks;
13. guided-tour focus, Escape close, and focus return;
14. application restart/reload and persisted product recovery.

Browser-visible API results included successful variant creation, preview, health, and
read routes (HTTP 200/201) plus the expected invalid-listing HTTP 400. Console errors and
warnings after the final responsive pass: 0.

The first desktop pass found a 12-pixel inner Product Workspace horizontal scrollbar;
the responsive split now collapses before the persistent navigation rails constrain the
main content. Final document and main-view scroll widths equal their client widths at
both qualified viewports. Mobile topbar and workflow rails remain intentionally
horizontally scrollable while the page itself does not overflow.

## 9. Automated qualification

| Check | Result |
| --- | --- |
| Step 24 target suite | 28 passed |
| Pairwise flagship render matrix | 7 passed |
| ASCII/language policy plus RU flagship | 16 passed |
| Full repository regression | 833 passed, 5 skipped, 1 warning, 142.73 s |
| Scale restart: 1,000 knowledge / 50 masters / 36 variants | 16.25 s call; threshold < 30 s |
| Python compilation | passed |
| JS syntax (`app.js`, `repurpose.js`) | passed |
| EN/RU key parity | 1,974 / 1,974 |
| `git diff --check` | passed |
| Browser console | 0 errors/warnings |

The five skips are explicit environment/provider cases:

- paid ElevenLabs smoke;
- paid OpenAI smoke;
- two real FFmpeg/ffprobe integration cases (tools unavailable);
- opt-in local visual-provider smoke.

The remaining warning is Windows ACL behavior preventing pytest from writing
`.pytest_cache`; test collection, isolation, and results are unaffected.

## 10. Security and privacy

- The UI server remains loopback-only and single-user.
- The fixture and core Step 24 workflow make zero network/provider calls.
- New HTTP routes delegate to typed command services and retain strict request parsing.
- Product/export IDs are resolved through contained stores; immutable download selection
  and archive-name validation prevent arbitrary path selection.
- Customer packages exclude internal provenance, validation, paths, and diagnostics.
- Support diagnostics remain bounded and exclude product copy, secrets, and local paths.
- No API key, token, credential, personal data, or real marketplace account was used.

The complete repository security, provider-consent, traversal, archive, redaction, and
loopback tests are included in the 833-test regression.

## 11. Known limitations

1. Marketplace profiles are offline snapshots; current Etsy rules must be checked by a
   human immediately before publication.
2. There is no live publishing, marketplace authentication, competitor scraping, sales
   forecasting, or pricing recommendation.
3. Output is deterministic sRGB/home-print oriented; CMYK and professional prepress are
   not claimed.
4. Cross-language variants require a separately translated and reviewed master.
5. Legal/rights guidance is workflow support, not legal advice.
6. Independent PDF rasterization remains a release-environment follow-up.
7. Paid provider and real FFmpeg smoke tests remain opt-in/environment-dependent.
8. Remote freshness could not be re-verified because the GitHub remote required
   unavailable authentication. The branch was created from the locally qualified Step
   23 SHA above; no push, merge, rebase, or tag was performed.

## 12. Napoleon v1 handoff

The next real-product rehearsal should use a fresh runtime and a reviewed Napoleon
project rather than the synthetic fixture:

1. import and review the final script, fact report, scenes, and source-backed visuals;
2. record rights status for every selected image without auto-confirmation;
3. analyze Knowledge 2.0 and manually resolve Needs Review items;
4. create one master for each flagship and a coherent product line;
5. build only same-language variants from each reviewed master;
6. run Premium Product Health and resolve every blocker;
7. inspect A4/Letter PDFs, individual cards, answer keys, and exact listing mockups;
8. compare the local marketplace profile with the live publication rules;
9. export buyer and marketplace packages and archive their manifests/hashes;
10. obtain human content, design, rights, and publication approval.

This is prepared but intentionally not represented as completed: the current run uses
synthetic offline evidence, not a legally reviewed Napoleon commercial asset set.

## 13. Release decision

Step 24 is qualified for local deterministic product creation, variant composition,
rendering, validation, health assessment, listing preparation, and immutable packaging.
It is ready for a real Napoleon v1 rehearsal under the limitations and human review gates
above. External marketplace publication remains outside the qualified scope.
