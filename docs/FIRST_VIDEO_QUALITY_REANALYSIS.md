# First-Video Quality Reanalysis

Updated: 2026-08-08

## Scope and immutability

This is a read-only regression analysis of project
`memory_false_rehearsal` and export
`export_20260731T210925Z_ac88e023`. The approved final-script revision is
`rev_20260731T135112014872Z_fef08283`.

The command read the existing export, local context, approved scene plan, and
render validation into memory. It called deterministic analyzers directly and
did not call report writers, providers, or network services. No file under
`data/`, `output/`, or `exports/` was changed. No paid request was made.

The exported final-script file contains 1,030 words and 91 detected sentences.
Its raw UTF-8 SHA-256 is
`8d260b2ba50ce77c639ba238a8a2f726ad8caec0ea3bccaf97c64d4ee905300b`.
The older report's domain content hash is different because it hashes the
canonical revision value rather than the raw exported file bytes.

## Fact-check comparison

| Evidence | Old exported report | Current read-only analysis |
|---|---:|---:|
| Validator | `offline-local-fact-check/1` | current multilingual contract |
| Status | `passed` | `failed` |
| Extracted claims | 4 | 5 |
| Supported | 3 | 0 |
| Insufficient | not represented | 5 |
| Contradicted | 0 | 0 |
| Not checkable | 1 | 0 |
| Extraction suspicious | not represented | `true` |

The current extractor reports 0.485 claims per 100 words against a minimum
expected count of four and marks coverage suspicious. All five extracted
claims are insufficient under the current evidence matcher. The old passing
result is therefore incompatible with the current release gate and must not be
used as evidence that the script is factually supported.

This result does not assert that the claims are false. It says that the current
local evidence records and exact matching rules do not provide sufficient,
traceable support.

## Locale-aware content quality

The old export contains no `content_quality_report.json`. Current analyzer
`deterministic-content-quality/3`, run in the configured Russian locale,
returns `blocked`.

The blocking condition is suspicious factual-claim extraction. Warnings cover
the opening hook, conclusion, scene transitions, five insufficient claims, and
low factual-claim density. Other measured indicators are healthy: no duplicate
scene, repeated sentence, repeated n-gram, placeholder, or prohibited filler
was detected; estimated narration is 412 seconds against a 480-second target.

The 14-dimension editorial rubric returns `BLOCKED` and explicitly requires
human review. No manual approval was inferred or created by this reanalysis.

## Five scenes versus beat proposal

The approved legacy structure contains five scenes and no persisted beat plan.
The deterministic compatibility proposal produces 12 beats with this
distribution:

| Scene | Proposed beats |
|---|---:|
| `scene_001` | 2 |
| `scene_003` | 2 |
| `scene_002` | 3 |
| `scene_004` | 2 |
| `scene_005` | 3 |

The proposed story plan includes a core promise, opening hook, primary
question, causal spine, uncertainty boundary, evidence progression, re-hook,
mini-payoff, final payoff, practical conclusion, and callback. The proposal is
not persisted, approved, or represented as an edit to the released video.

## Visual cadence comparison

| Metric | Existing render | Beat-plan proposal |
|---|---:|---:|
| Meaningful event count | 20 asset holds | 64 planned events |
| Average cadence | 25.5294 s | 7.5 s |
| Maximum static/event duration | 32.6529 s | 8.25 s |
| Beat coverage | not available | 100% planned |
| Assigned-asset beat coverage | not applicable | 0% |
| Diversity score | not available | 97.49 structural points |
| Branded-card rate | not measured | 1.56% |

The proposal meets the structural 5-10 second cadence target. It does not
assign or create media. Perceptual duplicate rate, subtitle safe-area conflict,
and crop compatibility remain unmeasured. The diversity score is a disclosed
structural formula and is not evidence of artistic quality or retention.

## Existing technical render validation

The existing render remains technically valid:

- validation status `passed`, with all 17 recorded checks true;
- duration 509.208333 seconds;
- 1920x1080 at 24 fps;
- H.264 video and AAC audio;
- embedded subtitle track;
- output size 65,173,333 bytes;
- output SHA-256
  `61359d8e03ae5101b7717713fb5d609a12dd57b309b360668ae14efc1c1409ca`.

Technical validation does not override the factual, editorial, or visual-event
findings above.

## Proposed editorial work

1. Import each cited study as a distinct managed source and bind factual claims with source anchors.
2. Re-run the current multilingual fact checker until extraction is credible and every claim is supported or explicitly revised.
3. Strengthen the opening promise, causal transitions, and conclusion using the locale-aware warnings as evidence, then run the analyzer again.
4. Review and approve the 12-beat plan; revise beat functions where the deterministic compatibility proposal does not fit the intended narrative.
5. Replace the long asset holds with reviewed events and concrete assets, then measure duplicates, subtitle safe areas, and crop compatibility.
6. Complete the 14-item editorial checklist and title/thumbnail promise review.
7. Render and review a new revision before claiming a creative improvement.

## Decision

The old video is technically valid but does not satisfy the current factual and
creative quality gates. The new planning tools demonstrate a compliant proposal;
they do not change the old approved artifacts and do not prove that a better
video has been produced.
