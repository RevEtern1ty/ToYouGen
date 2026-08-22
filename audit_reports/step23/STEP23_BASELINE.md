# Step 23 Independent Repurpose Audit Baseline

- Recorded: 2026-08-22
- Audit branch: `Development-step-23-repurpose-quality-ux-hardening`
- Baseline HEAD: `a3fd47b5513651d204af57b7d69e4664682a1627`
- Audited branch: `Development-step-22-etsy-repurpose-studio`
- Step 21 comparison HEAD: `221957f3ca86cf44a94755641d11a6c4f1d86455`
- Worktree status before baseline: clean
- Step 21 to Step 22 changed-file count: 47
- Remote authentication repair: intentionally not attempted

## Independent initial qualification

The Step 22 result was rerun from this worktree with the exact locked dependency
versions installed into an ignored, disposable test directory. The Step 22 report's
numbers were not copied into this baseline.

```text
python -m pytest -q --basetemp .pytest-tmp-step23-baseline
798 passed, 5 skipped in 59.96s
```

The five skips are environment-conditional existing tests. No initial failure was
hidden or converted to a skip.

## Step 22 Repurpose module inventory

Domain:

- `core/domain/repurpose/models.py`
- `core/domain/repurpose/recipes.py`

Application:

- `builder_service.py`
- `command_service.py`
- `export_service.py`
- `ids.py`
- `knowledge_extractor.py`
- `knowledge_service.py`
- `product_service.py`
- `recommendation_service.py`
- `rendering_service.py`
- `validation_service.py`

Infrastructure and adapters:

- `core/infrastructure/storage/repurpose_store.py`
- `ui/backend/repurpose_handler.py`
- Repurpose route integration in `ui/backend/workspace_api.py`
- Browser module `ui/frontend/repurpose.js`
- shell/navigation/i18n/help integration in existing frontend modules

The top-level command service composes focused services. Initial inspection does not
show a single Etsy manager or a browser-only product source of truth. This is an
architectural observation only; lifecycle correctness remains to be hostile-tested.

## Browser navigation and API inventory

The existing video stages remain unchanged. Repurpose is an optional post-production
navigation entry with Overview, Knowledge, Products, Collections and Help subviews.

The local API exposes project-scoped routes for:

- overview and analysis;
- paginated/filterable knowledge listing, manual addition and review;
- recommendations and recipe/design/profile discovery;
- product list/create/get/update/duplicate/validate/approve/preview/render/export;
- immutable export history and ZIP download;
- collection list/create;
- bundle creation.

Preview bytes and export ZIPs have separate content routes. HTTP translation is in
`RepurposeHandler`; application rules are expected to remain in application/domain
services and will be audited independently.

## Canonical application commands

Command schema `repurpose_studio_v1` currently declares:

```text
overview.get
knowledge.analyze
knowledge.list
knowledge.review
knowledge.add
recommendations.get
recipes.list
products.list
products.create
products.get
products.update
products.duplicate
products.validate
products.approve
products.preview
products.render
products.export
products.exports
collections.list
collections.create
bundles.create
```

Analyze, recommend, validate, preview, render and export reuse the persistent job
application rather than a second Repurpose-specific scheduler.

## Persistent artifact inventory

Step 22 stores additive schema-v1 data below each managed project output root:

```text
repurpose/v1/
  knowledge/current.json
  knowledge/revisions/<revision>.json
  products/<product>/record.json
  products/<product>/revisions/<revision>.json
  products/<product>/validation/<revision>.json
  products/<product>/renders/<revision>/...
  products/<product>/cache/previews/<revision>/<profile>/...
  collections/<collection>.json
```

Immutable exports are stored below the configured export root:

```text
<topic>/repurpose/<product>/<export>/
  customer_files/
  listing/
  previews/
  internal/export_manifest.json
  customer_download.zip
```

Knowledge/product revisions and pointers use existing atomic storage helpers. Preview
cache and render material are classified separately. Corrupt-record, crash-recovery,
double-action and write-failure behavior is not yet proven by this baseline.

## Renderer inventory

`RepurposeRenderingService` is the backend authority. It uses the existing Pillow and
fpdf2 locks, renders raster page masters, embeds those full-page images in A4 or Letter
PDFs, writes 300-DPI individual card PNGs, and creates bounded preview PNGs. It records
file hashes, geometry, profile and font identity in a render manifest.

The renderer contains explicit text-fit/overflow signaling, safe-margin geometry,
image signature/decompression checks, and effective-DPI validation hooks. The baseline
tests inspect representative signatures, page dimensions and manifests, but they do
not prove visual quality across all recipes, both languages, difficult text, fonts or
all requested viewports. Step 23 must open and inspect the actual output.

## Recipe, design and marketplace inventory

- Tier 1: Fact Card Set, Timeline Card Set, Timeline Poster, Illustrated Mini Guide,
  Quiz and Answer Key.
- Tier 2: Person Card Set, One-page Reference, Study Guide, Matching Activity.
- Bundle: Learning Pack Bundle.
- Designs: Museum Archive, Vintage History, Minimal Modern, Dark Documentary, Kids
  Educational.
- Marketplace: centralized offline `etsy-local-v1` profile.

## Test inventory and confidence risks

Repurpose-specific tests at baseline:

| File | Test functions |
| --- | ---: |
| `test_repurpose_domain.py` | 9 |
| `test_repurpose_knowledge.py` | 2 |
| `test_repurpose_security_and_scale.py` | 9 |
| `test_repurpose_ui_contract.py` | 5 |
| Total | 25 functions / 29 executed cases |

The repository-wide suite provides broad regressions, but the dedicated browser UI
contract file is primarily static source-string verification. Existing domain tests do
exercise real persistence, rendering and ZIP creation, yet realistic imperfect project
classes, real restart during jobs, hostile write failures, detailed Unicode output,
cross-recipe EN/RU visual inspection, keyboard routes and the full viewport matrix are
not proven by the baseline alone.

## Legacy Etsy inventory

The legacy CLI producers remain present at:

- `core/production/products/etsy/generate_markdown.py`
- `core/production/products/etsy/generate_pdf.py`

Step 22 documentation says their behavior is unchanged. Step 23 will execute the legacy
path instead of accepting file presence as compatibility evidence.

## Existing Step 22 audit material

- `audit_reports/step22/ToYouGen_Step22_Repurpose_Studio_Report_2026-08-22.md`
- desktop product preview screenshot;
- desktop rebuilt validation screenshot;
- mobile overview screenshot;
- mobile Outdated product screenshot.

These are prior claims/evidence, not Step 23 qualification evidence. Step 23 will use a
fresh temporary runtime root and new deterministic fixtures.

## Baseline conclusion

The codebase has a substantive Repurpose implementation and a green initial suite, but
completion of Step 23 is unproven. The highest-confidence gaps at baseline are real
cross-recipe/Unicode output inspection, imperfect-project UX, actionable product health,
knowledge search/duplicate quality, save/dirty behavior, concurrency and crash recovery,
customer package inspection, full keyboard/mobile use, and realistic UI performance.
