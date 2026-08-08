# First Video Production Rehearsal

## Scope

Step 11 rehearsed the complete local browser workflow without paid provider
calls. Deterministic mock generation was followed by manual editorial replacement
with Russian-language production content. The preserved runtime remains ignored
by Git and was not modified by later read-only analysis.

Historical production profile:

- project ID: `memory_false_rehearsal`;
- topic, translated: "Why memory rewrites the past";
- video title, translated: "False Memories: How the Brain Rewrites Our Past";
- channel style: `Umbra Scientia`;
- content language: Russian;
- target duration: 480 seconds;
- active scenes: 5;
- approved final revision: `rev_20260731T135112014872Z_fef08283`;
- final script: 1,041 words, 7,585 characters, 32 lines.

The project under `data/memory_false_rehearsal`, its imported assets under
`output/memory_false_rehearsal`, and its packages under
`exports/memory_false_rehearsal` are designated production-rehearsal runtime.
They are intentionally preserved and not tracked.

## Timing log

Times are rounded active-work estimates. Local mock jobs do not represent live-
provider latency.

| Phase | Active time | Historical result |
|---|---:|---|
| Baseline inspection and sources | 15 min | Four research anchors and evidence limits prepared |
| Project-profile blocker fix | 25 min | Language, style, tone, and duration persisted end to end |
| Project and prompt previews | 6 min | Three prompt stages used the intended profile |
| Outline and duration | 10 min | Five sections totaling 480 seconds |
| Scene planning | 9 min | Five approved scenes in production order |
| Scene scripts | 15 min | Five approved Russian scripts |
| Assembly and legacy quality checks | 6 min | Approved final script and historical checks |
| Assets, readiness, export, restart | 10 min | READY fixture package survived restart |
| Status UX correction | 5 min | Byte-identical approved content displayed APPROVED |
| **Total active rehearsal time** | **101 min** | Complete local production rehearsal |

## Browser workflow

The operator created the profiled project, previewed all text prompts, edited and
approved the outline and scene plan, generated and replaced scene narration,
assembled the final script, and ran revision-bound validation and fact-checking.
Representative audio, subtitles, visuals, thumbnail, sources, credits, and
YouTube metadata were imported. The project reached READY, exported, restarted,
and reopened with persisted state.

The representative media in the initial rehearsal established import,
inspection, persistence, and export paths. Later steps produced the preserved
full local render. No automatic YouTube publication occurred.

## Editorial basis

The narration used these research anchors:

- Loftus and Palmer (1974), DOI `10.1016/S0022-5371(74)80011-3`;
- Roediger and McDermott (1995), DOI `10.1037/0278-7393.21.4.803`;
- Nader, Schafe, and LeDoux (2000), DOI `10.1038/35021052`;
- Schacter and Addis (2007), DOI `10.1098/rstb.2007.2087`.

The original editorial review avoided claims that questions can implant
arbitrary memories, confidence never correlates with accuracy, or one animal
fear-learning study explains every human autobiographical memory. Practical
record-checking suggestions were not presented as medical or legal advice.

## Historical quality result

The original version-one fact check reported four extracted claims: three
supported and one not checkable. Validation reported PASSED, and readiness
reported 14 of 14 checks. These values are historical evidence from the 2026-07
workflow, not current release qualification.

## Current read-only reanalysis

Phase 6 reran current analyzers without changing the production project or
calling providers:

- current fact check: FAILED, five extracted claims, zero supported and five
  insufficient; the extraction itself is suspicious and requires editorial
  inspection;
- current fourteen-dimension content-quality rubric: BLOCKED;
- proposed legacy story-plan upgrade: 12 beats distributed 2/2/3/2/3 across the
  five scenes;
- proposed visual plan: 64 events, 7.5-second average cadence, 8.25-second
  maximum static interval, and 97.49 structural-diversity score;
- historical render: 20 visual holds, 25.5294-second average and 32.6529-second
  maximum.

The preserved MP4 remains technically valid, but it must not be represented as
passing the current editorial or fact-check gate. See
`FIRST_VIDEO_QUALITY_REANALYSIS.md` for the complete evidence and required next
steps.

## Findings fixed during the rehearsal

| Severity | Finding | Resolution |
|---|---|---|
| P1 | Project creation omitted language, style, and duration | Added typed profile fields through UI, API, persistence, prompts, and export |
| P2 | Byte-identical approved artifacts displayed DRAFT | Status now reports APPROVED when draft and approved hashes match |
| P2 | Fast follow-up actions could briefly observe stale async state | Later polling and action-state work added bounded backoff and cross-tab coordination |
| P3 | Two nearby scene-generation controls had similar labels | Retained as low-risk copy/hierarchy cleanup |

## Exit state

- The local browser workflow is operational with mock/manual providers.
- Production runtime is preserved only in ignored local directories.
- Historical technical evidence remains reproducible.
- Current quality gates correctly require a new editorial revision before any
  publication claim.
- No paid provider requests, secrets, pushes, merges, or history rewrites were
  used during the rehearsal or reanalysis.
