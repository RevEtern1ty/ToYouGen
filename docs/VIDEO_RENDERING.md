# Local Video Rendering

The browser **Render** workspace assembles approved narration and approved
visual revisions into a local, revision-bound MP4. It uses FFmpeg and ffprobe
as local executables. Rendering never calls a paid service and never modifies
the approved source assets.

## Install and configure FFmpeg

Install a current FFmpeg build that includes `ffmpeg`, `ffprobe`, `libx264`, and
the AAC encoder. Both executables must be beside each other when an absolute
path is configured.

Verify the tools from PowerShell:

```powershell
ffmpeg -version
ffprobe -version
```

ToYouGen resolves one coherent FFmpeg/ffprobe pair in this order: the explicit
Settings path, `TOYOUGEN_FFMPEG_PATH` plus `TOYOUGEN_FFPROBE_PATH`, an
application-local `tools` or `bin` directory, and finally `PATH`. An explicit
or environment pair is strict and does not silently fall through when invalid.
Both executables receive a bounded `-version` smoke probe. **Doctor** and the
Render readiness panel report the selected source and whether both tools are
ready. Text, audio mock, and visual preparation remain usable when the tools are
missing, but **Start render** stays disabled.

## Required approved inputs

A normal render requires:

- the currently approved final-script revision;
- the approved active scene plan and approved scene-script revisions;
- a valid approved narration revision for every active scene;
- a valid approved primary visual revision for every active scene;
- current audio and visual manifests whose checksums match those revisions.

Changing an approved upstream revision makes the old plan and output
ineligible. The renderer does not silently reuse stale media. **Explicit
placeholder mode** can replace a missing visual with a visible slate for a
diagnostic render; it never inserts an unmarked black frame.

## Profile and assembly

The supported production profile is `youtube_1080p`:

| Field | Value |
| --- | --- |
| Frame size | 1920x1080 |
| Aspect ratio | 16:9 |
| Frame rate | Operator-selected, 1–120 FPS; default 30 |
| Video | H.264 through `libx264`, `yuv420p`, CRF 20 |
| Audio | AAC, 192 kbit/s, 48 kHz, stereo |
| Container | MP4 with fast-start metadata |

Scene order and timing come from approved manifests. Still images and clips
are scaled and padded without changing their originals. Motion can be
`static`, `slow_zoom`, or `slow_pan`. Transitions are either hard boundaries or
deterministic audio/video crossfades; crossfade duration is included in the
final timeline calculation.

Each scene narration is faded, normalized toward -16 LUFS, and peak-limited.
Optional background music must be imported as a `background_music` asset and
selected by its asset ID. It is looped for the program duration, faded in and
out, attenuated by the configured volume and ducking values, mixed with the
narration, normalized, and limited. Arbitrary client-supplied filesystem paths
are not accepted.

## Subtitles

`final.srt` is generated from the approved scene-script text. Provider timing
alignment is used when the approved audio revision contains it; otherwise the
scene duration is the explicit fallback. Timing must remain monotonic, within
scene bounds, and within the configured crossfade overlap. Every subtitle text
hash is checked against the approved narration text.

The operator can keep the SRT as a sidecar, embed it as an MP4 `mov_text` track,
burn it into the picture, or do both. The subtitle revision is immutable and is
bound to the exact final-script and scene-script revisions.

## Jobs, cancellation, and resume

Before starting, use **Preview plan** to inspect scene count, estimated
duration, plan ID, and plan SHA-256. The preview is rejected when its computed
duration exceeds `video.max_duration_sec`; equality is allowed. **Start
render** creates a persistent job. The screen shows stage progress, logs,
cancellation, validation, current preview, and prior video revisions.

FFmpeg is invoked only with argument arrays and `shell=False`. The job stores:

- the request and deterministic render plan;
- FFmpeg version and every exact argument array;
- stage timing, exit code, bounded stdout/stderr diagnostics, and logs;
- temporary paths and checksum-marked scene intermediates;
- cancellation state and the final result revision.

Cancellation is cooperative between FFmpeg stages. A retry resumes only a
scene intermediate whose completion marker matches both the plan checksum and
the file checksum. Failed, cancelled, corrupt, or invalid results remain in
diagnostic history and never replace the current validated video.

Generation and render work share a bounded scheduler. The default global limit
is four running tasks with 32 queued; only one render runs at a time. A full
queue returns an actionable error instead of creating an unbounded thread.

Persistent render data lives under:

```text
output/<topic>/text_factory/render/
  index.json
  jobs/<job_id>/
    job.json
    plan.json
    log.txt
    failure.json          # only after a failure or cancellation
    work/
  revisions/<video_revision_id>/
    final_video.mp4
    revision.json
    render_manifest.json
    media_validation.json
  subtitles/<subtitle_revision_id>/
    final.srt
    revision.json
```

## Media validation

After FFmpeg exits successfully, ffprobe verifies the MP4 container, H.264
video, AAC audio, expected 1920x1080 resolution and 16:9 aspect ratio, selected
FPS, duration tolerance, audio presence and synchronization, scene
intermediates, subtitle artifact, optional subtitle track, file size, and
SHA-256 checksum. A separate FFmpeg EBU R128 pass verifies integrated loudness
between -18 and -14 LUFS and true peak at or below -1 dBFS.

Only a passing validation report publishes a current video revision. The
revision and render manifest record the source revision maps, plan hash,
FFmpeg version, commands, timing, output checksum, duration, resolution, FPS,
codecs, size, subtitle revision, and validation state.

## Export integration

The normal first-video export remains available with warnings when no final
render exists. When a current validated render matches the approved final
script, the immutable export also contains:

```text
video/final_video.mp4
video/render_manifest.json
video/media_validation.json
subtitles/final.srt
metadata/youtube_metadata.json
```

The package manifest records the video, render-manifest, subtitle, final-script
revision IDs, plan hash, output hash, and validation status. Missing,
checksum-invalid, failed, stale, or over-limit video revisions are never copied.
Export readiness reports `render.duration_limit` when the current validated
render exceeds `video.max_duration_sec`.

## Tests

The regular suite uses deterministic fake runners and probes, so it requires no
media tools and makes no external calls. `tests/test_real_ffmpeg_rendering.py`
is the isolated one-scene real-media integration test. It runs when both
FFmpeg and ffprobe are available and otherwise skips with an explicit reason.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_real_ffmpeg_rendering.py -q
```

See [Troubleshooting](TROUBLESHOOTING.md) when readiness is blocked or media
validation fails.
