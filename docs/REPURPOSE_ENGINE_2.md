# Digital Product Engine 2.0

Digital Product Engine 2.0 is the Step 24 evolution of Repurpose Studio. It turns one
reviewed project knowledge base into controlled master products, variants, product
lines, listing assets, buyer-safe packages, and immutable exports. The workflow is
local-first and does not add a gate to video production.

## Architecture

The request path remains layered:

`Product Workspace -> local HTTP adapter -> application service -> typed domain -> store/renderer`

| Service | Responsibility |
| --- | --- |
| `DigitalProductEngineService` | v1 reconciliation, relations, variants, product lines, and selective dependency staleness |
| `RecommendationService` | deterministic opportunity status, dimension scores, reasons, blockers, and defaults |
| `CompositionService` | immutable pages and blocks shared by preview and final rendering |
| `ProductHealthService` | nine-area Draft, Production, and Premium qualification |
| `ListingStudioService` | buyer experience and mockups derived from actual staged artifacts |
| marketplace adapters | versioned local file-count and file-size packaging contracts |

Business rules live in these services, not in HTTP handlers or JavaScript. All writes use
the existing contained project/output/export roots and atomic publication helpers.

## Knowledge 2.0

The engine understands 15 types: Fact, Event, Person, Place, Concept, Question,
CauseEffect, Comparison, Statistic, Definition, Relationship, Period, Claim,
VisualCandidate, and LearningObjective. Each current node retains revision identity,
origin hash, provenance, review state, rights information, and product usage. Typed
relations include causal, comparative, chronological, part-of, related-to, and
prerequisite links.

Deterministic extraction and manual review remain sufficient for the full workflow.
The opportunity engine never presents its score as predicted sales. It reports stable
rule versions, explainable dimensions, missing inputs, blockers, and suggested defaults.

## Flagship recipes

The latest public recipe registry exposes five version-2 flagships while retaining
historical version-1 contracts for old products:

| Recipe | Composition | Customer output |
| --- | --- | --- |
| Fact / Knowledge Card Set | four cards per sheet; front-only, front/back, or individual-card mode | A4/Letter PDF, optional 300-DPI card PNGs, preview |
| Timeline Poster | vertical, horizontal, or museum timeline | A4/Letter PDF and preview |
| Illustrated Mini Guide | cover plus balanced editorial sections | A4/Letter PDF and preview |
| Quiz + Worksheet Pack | quiz, exact answer key, and matching worksheet | A4/Letter PDF and preview |
| Learning Bundle | exact approved member revisions and exports | buyer ZIP plus marketplace package |

Variants bind an immutable master revision and control page size, audience, theme,
density, content count, marketplace profile, product-specific overrides, and recipe
options. Their language must match the master revision; a translated language requires
a separately reviewed translated master. Card ordering supports master, title, and
chronological order. Master knowledge is never mutated by an override.

## Design and composition

Design System 2.0 supplies six tokenized themes: Museum Archive, Documentary, Vintage
Editorial, Modern Reference, Academic Clean, and Illustrated Learning. Layout families
are shared across recipes rather than copied into isolated generators.

Preview and final rendering call the same composition service. A saved composition hash
captures the source revision, variant, profile, geometry, ordering, page/block decisions,
and design identity. Preview pixels are bounded and rebuildable; final render and export
files are full-quality and immutable.

## Product Health

Product Health evaluates content, factual/provenance, visual, layout, print, rights,
buyer experience, listing, and marketplace compatibility. Stable reason codes make the
result testable and localizable. A blocker always overrides the numerical score.

- Draft is useful while composing and tolerates incomplete work.
- Production requires a sellable, internally consistent local package.
- Premium applies stricter completeness and presentation expectations.

Rights are never auto-confirmed. Restricted rights block. Unknown manual rights require
an explicit persisted confirmation. The result is workflow guidance, not legal advice.

## Listing, buyer experience, and packages

Listing mockups are generated from actual rendered pages or member previews. The buyer
experience manifest derives the file count, formats, page counts, printing notes, and
digital-product notice from staged customer artifacts. Listing copy, previews, customer
files, and internal evidence remain physically separated.

`customer_download.zip` contains only customer deliverables. The marketplace package
contains the buyer ZIP plus listing copy and mockups. Internal product, provenance,
validation, variant, and render manifests never enter the buyer ZIP.

## Persistence, compatibility, and limits

See [ADR-003](ADR-003-DIGITAL-PRODUCT-ENGINE-2.md) for the additive migration decision.
Step 22/23 product revisions, approvals, exports, Etsy profiles, and legacy Etsy CLI
producers remain supported and are not rewritten.

Step 24 deliberately does not provide live Etsy publishing, sales forecasting,
competitor research, automatic legal judgement, arbitrary freeform layout, CMYK press
output, or paid-provider dependence. Output is deterministic sRGB and home-print focused.

## Local API additions

The local workspace API adds thin routes for engine state, relation updates, variant
creation and preview, product-line creation, and Product Health. Existing product,
approval, listing, validation, render, export, and download routes remain compatible.

For a reproducible QA dataset, run:

```powershell
python scripts/create_step24_product_engine_fixture.py --runtime-root C:\path\to\disposable-runtime
```

The target must be a disposable absolute directory. The script performs no network calls
and never touches a real user project.
