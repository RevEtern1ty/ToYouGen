# First Full Video Release Report

## Status

The preserved first-video package is a technically valid local production
artifact, not a currently approved publication candidate. The historical export
is READY and contains the MP4, subtitles, approved script revision, manifests,
metadata, thumbnail, source records, credits, and quality reports. Automatic
YouTube publication was not performed.

Current editorial status is BLOCKED because Phase 6 reanalysis with the current
fact-check and fourteen-dimension quality model did not pass. A new editorial
revision, source review, visual plan, render, and manual pre-publish review are
required before publication.

## Artifact identity

- project: `memory_false_rehearsal`;
- title, translated: "False Memories: How the Brain Rewrites Our Past";
- channel and style: `Umbra Scientia`;
- content language: Russian;
- target: 8 minutes, `youtube_1080p`;
- active scenes: 5;
- approved script revision: `rev_20260731T135112014872Z_fef08283`;
- final video revision: `video_8c0920a68a584641ac81f7e52da39c3b`;
- final export: `export_20260731T210925Z_ac88e023`.

The export is stored under the ignored local project runtime. It is not part of
the Git release archive.

## Historical production process

1. The project profile, local sources, style, language, duration, providers, and
   active prompt revisions were reviewed in the browser.
2. The outline, five scene plans, scene narration, and final script were edited
   and approved. The original validation and version-one fact check ran against
   the approved revision.
3. Five local Russian voiceover tracks were produced. A first timing variant was
   rejected; adjusted variants were approved and assembled into final AAC.
4. Twenty original 1920x1080 scene cards filled four slots per scene, and a
   separate thumbnail was approved. Authorship, source, and commercial-use
   records were stored.
5. A render plan and readable SRT were created. FFmpeg produced H.264/AAC output
   with a separate subtitle track.
6. Container, stream, synchronization, loudness, silence, black-frame, and
   freeze checks were run, followed by selected visual inspection.
7. The UI created the final export and all manifest checksums were reverified.

The production window was 98 active minutes on 2026-07-31/2026-08-01 in the
Europe/Kiev time zone. Text used mock generation plus manual editing; voiceover
used Windows SAPI; images were generated locally with Pillow; FFmpeg was local.
No paid API or external account was used, so variable provider cost was $0.

## Defects fixed during production

| Priority | Defect | Fix and verification |
|---|---|---|
| P1 | Crossfade shortened video below audio duration | Streams are padded/trimmed to render-plan duration; real two-scene FFmpeg regression added |
| P2 | `slow_zoom` produced a static image | `zoompan` uses duration-derived frame count and zoom step; final freeze analysis passed |
| P2 | Original SRT used oversized multiline cues | Narration is split into proportional cues of at most 92 characters; 86 cues preserve the full normalized text |
| P1 | Real FFmpeg tests could not use configured portable binaries | Test runner supports `TOYOUGEN_FFMPEG_PATH` and `TOYOUGEN_FFPROBE_PATH` |
| P2 | One-second job polling redrew navigation | Navigation redraw is content-sensitive; later work added hidden-tab backoff and cross-tab coordination |
| P1 | Export omitted versioned audio records | Export now includes audio manifest, final AAC, and five approved WAV revisions with checksum metadata |

## Technical media evidence

- container: MP4;
- video: H.264, 1920x1080, 24 fps;
- audio: AAC;
- container duration: 509.208333 seconds;
- audio duration: 509.187 seconds;
- duration delta: 0.021 seconds;
- file size: 65,173,333 bytes;
- SHA-256: `61359d8e03ae5101b7717713fb5d609a12dd57b309b360668ae14efc1c1409ca`;
- integrated loudness: -15.9 LUFS;
- true peak: -4.0 dBFS;
- subtitles: separate embedded track plus external SRT, 86 cues;
- normalized subtitle/script match: 7,296 of 7,296 characters.

Historical media analysis reported no black interval of at least 0.05 seconds,
freeze interval of at least 2 seconds, or silence interval of at least 1 second
below -45 dB. All five scenes, twenty active visual slots, and four crossfades
were present. The export contains 116 files totaling about 92.13 MiB, with no
missing member or checksum mismatch.

## Historical versus current quality evidence

The original fact-check result was PASSED: four claims, three supported, one not
checkable. That result belongs to the older analyzer and is retained for audit
provenance.

Current read-only reanalysis produced:

- fact check FAILED: five extracted claims, zero supported, five insufficient;
- current content-quality rubric BLOCKED;
- proposed 12-beat story plan and 64-event visual plan;
- 7.5-second proposed average visual cadence versus 25.5294 seconds in the
  preserved render;
- 8.25-second proposed maximum static interval versus 32.6529 seconds in the
  preserved render;
- 97.49 proposed structural-diversity score.

These results do not invalidate the file checksum or media conformance. They do
invalidate any claim that the old package meets current editorial publication
criteria.

## Package contents

The historical export contains final video and render manifests, external SRT,
approved full and per-scene scripts, scene/audio/visual manifests, final AAC and
five approved WAV files, twenty approved visuals, thumbnail and licensing
metadata, YouTube metadata, sources and credits, fact-check and validation
reports, and an export manifest with SHA-256 for every file.

## Required publication steps

1. Create and approve a new 12-18 beat StoryPlan with explicit promise/payoff
   and source anchors.
2. Complete the fourteen-dimension manual editorial checklist and resolve the
   current fact-check extraction and evidence gaps.
3. Select an aligned title and thumbnail hypothesis through explicit manual
   review.
4. Produce a 5-10 second visual-event plan, generate qualified assets, and make
   a new render/export without overwriting the preserved evidence.
5. Watch and listen to the complete new MP4, including names, terminology,
   scene joins, subtitle timing, and final payoff.
6. Upload manually only after the current gates pass; automatic publication is
   intentionally outside ToYouGen.
