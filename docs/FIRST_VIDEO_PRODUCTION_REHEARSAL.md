# First Video Production Rehearsal

## Scope

Step 11 rehearsed the complete local browser workflow for the first video without paid provider calls. The rehearsal used the deterministic mock provider for generation, then replaced the generated drafts with editorially reviewed Russian content through the browser UI.

Production profile:

- Project ID: `memory_false_rehearsal`
- Topic: `Почему память переписывает прошлое`
- Video title: `Ложные воспоминания: как мозг переписывает наше прошлое`
- Channel style: `Umbra Scientia`
- Language: `Russian`
- Target duration: `480` seconds
- Active scenes: `5`
- Final script: `1,041` words, `7,585` characters, `32` lines

The ignored local project under `data/memory_false_rehearsal/`, its imported assets under `output/memory_false_rehearsal/`, and its package under `exports/memory_false_rehearsal/` are the explicitly designated rehearsal runtime. They are intentionally preserved for later production steps and are not tracked by Git.

## Timing Log

The timing values are rounded active-work estimates. Browser generation jobs were local and deterministic, so they do not represent real-provider latency.

| Phase | Active time | Result |
| --- | ---: | --- |
| Baseline inspection and source preparation | 15 min | Four research anchors and explicit evidence limits prepared |
| Project profile blocker diagnosis and implementation | 25 min | Language, style, tone, and duration persisted end to end |
| Project creation and prompt previews | 6 min | All three prompt stages rendered with the intended profile |
| Outline editing, duration balancing, and approval | 10 min | Five sections totaling exactly 480 seconds |
| Scene planning, reorder, editing, and approval | 9 min | Five approved scene plans in production order |
| Scene-script generation, editorial rewrite, and approval | 15 min | Five approved Russian scripts totaling 1,001 narration words |
| Final assembly and quality checks | 6 min | Approved 1,041-word assembled script; validation and fact-check passed |
| Representative assets, metadata, readiness, export, and restart | 10 min | READY package with 14 of 14 checks and 61 files |
| Status UX correction and browser verification | 5 min | Approved artifacts display APPROVED when the draft is byte-identical |
| **Total active rehearsal time** | **101 min** | Complete local production rehearsal |

## Browser Workflow Result

The operator workflow was completed through the browser UI:

1. Created the project with Russian language, Umbra Scientia style, and an eight-minute target.
2. Reviewed the outline, scene-plan, and scene-script prompt templates.
3. Rendered previews for all three stages and verified that the profile variables were present.
4. Generated and edited a five-section outline, balanced it to 480 seconds, saved a draft, and approved it.
5. Generated five scenes, reordered the evidence sequence, edited every scene, and approved the scene plan and individual scenes.
6. Generated all missing scene scripts, replaced mixed-language mock output with reviewed Russian narration, and approved every scene script.
7. Assembled the approved scene scripts, normalized the final title, saved the final draft, and approved revision `rev_20260731T135112014872Z_fef08283`.
8. Ran revision-bound validation and fact-check jobs.
9. Imported one representative visual for every active scene, a readable 12-second WAV, a thumbnail, and a timed SRT file.
10. Saved YouTube title, description, and tags, reached READY, created the package, restarted the server, and verified the restored state in the browser.

The representative WAV, PNG, thumbnail, and SRT files are readiness fixtures only. They establish that the import, inspection, persistence, and export paths work; Steps 14 and 15 remain responsible for production TTS and production visuals.

## Editorial Review

The final narration opens with two sincere but conflicting recollections and states the central distinction between confidence and accuracy within the first thirty seconds. The sequence moves from an internally generated semantic lure to post-event wording, then to the narrower reconsolidation evidence and a practical conclusion.

The script uses these research anchors:

- Loftus and Palmer (1974), DOI `10.1016/S0022-5371(74)80011-3`
- Roediger and McDermott (1995), DOI `10.1037/0278-7393.21.4.803`
- Nader, Schafe, and LeDoux (2000), DOI `10.1038/35021052`
- Schacter and Addis (2007), DOI `10.1098/rstb.2007.2087`

Evidence limits are explicit. The script does not claim that a question can implant arbitrary memories, that confidence never correlates with accuracy, or that an animal fear-learning experiment directly describes every human autobiographical memory. Practical suggestions are neutral record-checking techniques and are not presented as medical or legal advice.

## Quality and Readiness

Validation result:

- Status: `PASSED`
- Bound revision: `rev_20260731T135112014872Z_fef08283`
- Word count: `1,041`
- Character count: `7,585`
- Line count: `32`

Fact-check result:

- Status: `PASSED`
- Claims checked: `4`
- Supported: `3`
- Uncertain: `0`
- Contradicted: `0`

Publish readiness reached `READY` with all `14 of 14` checks ready. The status survived a complete local server restart.

## Export

- Export ID: `export_20260731T135544Z_bc6a441c`
- Local path: `exports/memory_false_rehearsal/export_20260731T135544Z_bc6a441c`
- Manifest status: `READY`
- Included files: `61`
- Missing required assets: none
- Warnings: none

The package contains the approved revision map, effective project configuration, active prompt revision map, rendered prompt records, validation and fact-check reports, final and per-scene scripts, representative audio, subtitles, visuals, thumbnail, sources, credits, and YouTube metadata.

## Findings and Fixes

| Severity | Finding | Resolution |
| --- | --- | --- |
| P1 | Browser project creation could not set language, style, or target duration, so generated outlines silently used English documentary defaults and 1,800 seconds. | Added typed generation-profile fields from the create form through API, project initialization, configuration loading, provider settings, prompt input, and exported effective configuration. |
| P2 | Successfully approved artifacts continued to display DRAFT because the frontend prioritized the presence of a retained draft over the approval. | The status helper now reports APPROVED when draft and approved content hashes match, while a genuinely changed draft remains DRAFT and stale status retains precedence. |
| P2 | Mutating buttons remain enabled while asynchronous work refreshes, so a fast follow-up observation can briefly appear unchanged. | Logged for a later usability pass; no data-loss or duplicate-mutation failure was observed in the rehearsal. |
| P3 | Scene generation is available from two nearby controls with similar labels. | Logged as low-risk copy and hierarchy cleanup for the dedicated usability step. |

No P0 issues remained. Both the P1 workflow blocker and the repeated misleading P2 status were fixed in Step 11.

## Verification Commands

The Step 11 gate uses:

```text
.venv/Scripts/python.exe -m pytest -q --basetemp=.t
.venv/Scripts/python.exe -m compileall -q core ui tests
node --check ui/frontend/app.js
node --check ui/frontend/state.js
node --check ui/frontend/views.js
git status --short
```

Targeted coverage includes topic profile persistence, the complete browser backend workflow, frontend profile and status contracts, and configuration source consistency. The exact post-stage commit is retested after staging and committing, and temporary test directories are removed before the final clean-tree check.

## Exit State

- The complete first-video browser workflow is operational with the local mock provider.
- All text artifacts are approved and their status is represented correctly.
- Validation, fact-check, readiness, export, and restart persistence are green.
- The rehearsal runtime is intentionally preserved only in ignored local directories.
- No secrets, paid provider requests, pushes, merges, or history rewrites were performed.
