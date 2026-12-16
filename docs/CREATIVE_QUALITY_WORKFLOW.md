# Creative Quality and Scale Workflow

Updated: 2026-08-08

## Scope

This contract adds explicit story, editorial, visual-event, thumbnail-promise,
and scale controls without representing deterministic indicators as artistic
judgment. It applies to the browser workflow and preserves compatibility with
legacy outline and scene-plan revisions.

## Story planning

An outline carries a versioned `story_plan` with audience, core promise,
opening hook, primary question, causal spine, uncertainty, evidence
progression, curiosity gaps, re-hooks, mini-payoffs, final payoff, practical
conclusion, callback, optional CTA, and a channel strategy preset.

Every planned scene carries ordered beats. Each beat records its narrative
function, script range, visual intent, expected duration, evidence requirement,
source IDs, and optional re-hook or payoff. The deterministic compatibility
upgrader targets 12-18 beats for an 8-10 minute plan while retaining existing
stable scene IDs and accepted legacy records.

## Editorial rubric and source anchors

Content analysis publishes measured evidence, status, explanation, and
remediation for exactly these dimensions:

1. Hook clarity
2. Promise clarity
3. Causal progression
4. Scene necessity
5. Evidence integration
6. Transition quality
7. Repetition
8. Cognitive load
9. Visualizability
10. Pacing
11. Payoff
12. Conclusion
13. Language quality
14. Source coverage

Objective indicators may pass automatically. Human-judgment dimensions cannot
be automatically marked as passed. A revision- and content-hash-bound manual
review must acknowledge every dimension and record either `APPROVED` or
`REVISIONS_REQUIRED`. The analyzer remains a decision aid; it is not a single
creative score.

Editors may use `[source:<source_id>]` anchors. Anchors remain available for
provenance and editorial inspection, while audio generation, visual prompt
generation, render narration, and subtitles remove them from viewer-facing
text.

## Visual-event planning

The visual workspace derives events from approved story beats. The target is
one meaningful event every 5-10 seconds on average. Events disclose purpose,
intent, type, timing, motion mode, and source IDs. Branded cards are bounded as
anchors instead of being selected for every shot.

The plan reports:

- average event cadence;
- maximum static duration;
- exact descriptor duplicate rate;
- perceptual duplicate rate when assigned assets make it measurable;
- consecutive same-type count;
- motion presence;
- subtitle safe-area conflicts when composed frames exist;
- crop compatibility when concrete assets and target crops exist;
- planned and assigned beat coverage;
- branded-card rate;
- a disclosed five-component diversity formula.

Perceptual duplicates, safe areas, and crop compatibility remain `null` until
the required media exists. Structural metrics never assert that the artistic
result is good. A human editor must review meaning, accuracy, composition, and
viewer impact.

## Title and thumbnail promise review

The visual workspace provides three deterministic title/thumbnail hypotheses
bound to the approved outline and final-script revisions. Each hypothesis
discloses its angle, title, thumbnail text and concept, promise basis, evidence
boundary, misleading-risk note, and automated signals.

Manual review selects one hypothesis and acknowledges promise match, evidence
boundary, title/thumbnail consistency, and misleading risk. The decision and
notes are immutable, revision-bound evidence. This is a promise-alignment
workflow, not an automated prediction of click-through rate.

## Performance and resource budgets

The single-user scale gates are:

| Surface | Fixture | Budget |
|---|---|---:|
| Project list | 100 projects | p95 below 150 ms |
| Workspace | 100 scenes and at least 1,000 revisions | p95 below 250 ms |
| Histories and assets | 1,000 revisions and 500 assets | 100 records per page maximum |
| Render planning | 100 scenes, one hour | below 500 ms and below 1 MB serialized |
| Export and backup | 128 MiB synthetic project file | streamed hashing and verified backup |

Project summaries are persisted and invalidated by bounded state markers.
Workspace revision lists reuse immutable records and invalidate on revision-ID
changes. List routes return cursor pagination metadata. Full records remain
available through explicit detail routes.

Job polling uses recursive timeouts: 1.5 seconds for active work, 15 seconds
when visible and idle, and no network request from a hidden tab. A content-free
20-second local lease limits redundant polling across visible tabs. If browser
storage is unavailable, each tab falls back to the same bounded schedule.
Scheduler capacity, queue limits, single-render serialization, immediate
cancellation acknowledgement, and upload disk reserve are regression-tested.
No content or secret values are stored in the polling lease.

## Operator sequence

1. Approve an outline with a reviewed story plan.
2. Approve a scene plan containing meaningful beats.
3. Add source anchors at factual claims where managed sources exist.
4. Run locale-aware content analysis.
5. Complete all 14 editorial checklist items and record the decision.
6. Review the beat-level visual-event plan and replace unsuitable intents.
7. Assign and validate concrete assets; then inspect duplicate, crop, and safe-area results.
8. Review title/thumbnail hypotheses and record promise alignment.
9. Treat machine warnings and manual `REVISIONS_REQUIRED` decisions as editorial work, not as creative approval.

## Verification

The main contracts are covered by:

- `tests/test_structured_text_contracts.py`;
- `tests/test_editorial_quality_rubric.py`;
- `tests/test_visual_event_planning.py`;
- `tests/test_thumbnail_hypotheses.py`;
- `tests/test_project_listing_performance.py`;
- `tests/test_workspace_performance.py`;
- `tests/test_pagination_contract.py`;
- `tests/test_phase6_scale_contracts.py`;
- `tests/test_frontend_workflow_contract.py`;
- `tests/test_reliability_contracts.py`.

No paid provider call is required by any of these contracts.
