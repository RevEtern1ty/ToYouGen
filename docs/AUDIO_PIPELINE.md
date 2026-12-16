# Scene Audio Pipeline

ToYouGen provides a revision-bound narration workflow for approved scene
scripts. It supports deterministic mock audio, manual audio import, and an
ElevenLabs production adapter. Generation is always explicit: opening a project,
running tests, and previewing pronunciation text never sends a paid request.

## Operator Workflow

1. Approve every scene script and assemble and approve the final script.
2. Open **Audio** and review the project voice profile and provider diagnostics.
3. Optionally edit the pronunciation dictionary and preview a short text
   fragment. The preview shows the effective provider text locally.
4. Select scenes and use **Generate selected**, or use **Generate missing**.
   **Regenerate selected** bypasses the cache and creates new revisions.
5. Listen to each draft, inspect duration, format, sample rate, cost metadata,
   loudness, peak, silence, and validation messages.
6. Use **Import replacement** when narration was recorded or generated outside
   ToYouGen. Import creates an immutable manual source revision and a derived
   normalized draft; it never replaces the approved revision in place.
7. Approve valid scene drafts individually.
8. Use **Build manifest** after every active scene has current approved audio.
   The manifest records scene timing and creates the final WAV or AAC file.

Changing an approved final-script or scene-script revision makes older audio
stale. A stale revision remains playable and auditable, but cannot be used to
build a current manifest.

## Providers And Secrets

- `mock` creates deterministic PCM16 WAV files and character-level alignment.
- `manual` disables provider generation but keeps the import, normalization,
  validation, approval, and manifest workflow available.
- `elevenlabs` calls the fixed `https://api.elevenlabs.io/v1` API root. The API
  key is read from ignored operator secret storage or `ELEVENLABS_API_KEY`; it
  is never returned by the API or persisted in an audio revision.

The production adapter uses ElevenLabs' timestamped text-to-speech endpoint so
the response alignment can seed later subtitle timing. The request maps the
voice ID, model, output format, voice settings, and optional previous/next scene
text. Response headers record the request ID, trace ID, and character cost.
Retries are bounded and honor `Retry-After` for rate limits. Authentication,
billing, quota, and other non-retryable errors fail immediately with secrets
redacted.

Official references:

- [Text to Speech API](https://elevenlabs.io/docs/api-reference/text-to-speech/convert/)
- [Text to Speech with timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps?explorer=true)
- [API authentication](https://elevenlabs.io/docs/api-reference/authentication)
- [Response headers and request IDs](https://elevenlabs.io/docs/api-reference/introduction/)
- [API errors and rate limits](https://elevenlabs.io/docs/eleven-api/resources/errors)

## Revision And Cache Semantics

Each `AudioRevision` binds the audio to the topic, approved final-script
revision, scene ID, approved scene-script revision, effective text checksum,
provider, model, voice, settings, request ID, duration, encoding, sample rate,
channel count, audio checksum, generation time, alignment, and cost metadata.

Provider bytes are stored as a `generated` or `manual` source revision. Audio
processing creates a separate `normalized` WAV draft whose
`parent_audio_revision_id` points at that source. Cache reuse also creates a new
scene revision instead of sharing a mutable path. Generating or importing a new
draft updates only the draft pointer; the approved pointer changes only after an
explicit successful approval.

The cache fingerprint includes effective text, the full voice profile, and the
pronunciation entries used by the request. Identical text and configuration can
reuse validated bytes. **Regenerate selected** deliberately bypasses this cache.

Files live below:

```text
data/<topic>/pronunciation.json
output/<topic>/text_factory/audio/
  index.json
  revisions/<scene>/<audio_revision>/audio.<ext>
  revisions/<scene>/<audio_revision>/revision.json
  validation/<audio_revision>.json
  manifest.json
  final/<manifest_id>.wav|aac
```

## Processing And Delivery Targets

The project default is a mono 44.1 kHz PCM16 WAV intermediate, with AAC at
192 kbps for final delivery. A project may choose 48 kHz or stereo, but every
approved scene in one manifest must have consistent parameters.

The default narration targets are:

- integrated narration loudness: `-16 LUFS`;
- true peak ceiling: `-1.5 dBFS`;
- conservative leading/trailing silence threshold: `-50 dBFS`;
- maximum reported silence run: `2 seconds`;
- scene-duration warning tolerance: `40%`.

WAV PCM16 inspection, channel conversion, sample-rate conversion, conservative
edge trimming, RMS fallback measurement, peak limiting, and concatenation work
without external tools. FFmpeg and ffprobe are used when available and are
required for compressed input normalization, compressed metadata validation,
and AAC final encoding. The fallback loudness value is explicitly labelled
`pcm_rms_fallback`; it is not presented as an EBU R128 measurement.

Processing is non-destructive. Source bytes remain immutable, normalization
publishes a derived revision, and failed processing never overwrites an earlier
approved revision.

## Validation And Subtitle Timing Foundation

An `AudioValidationReport` checks that audio is decodable, has positive
duration, matches the configured sample rate and channel count, stays below the
peak ceiling, and reports duration mismatch and long silence. Approval requires
a valid report bound to the exact audio checksum.

`AudioManifest.segments` follow active scene order and record scene ID, audio
revision, narration text and checksum, start, end, duration, source path, and
provider alignment. These deterministic offsets and character timestamps are
the timing foundation for subtitle generation in a later stage.

## HTTP API

The local browser uses these project-scoped endpoints:

```text
GET  /api/topics/<topic>/audio
PUT  /api/topics/<topic>/audio/profile
POST /api/topics/<topic>/audio/generate
PUT  /api/topics/<topic>/audio/pronunciation
POST /api/topics/<topic>/audio/pronunciation/preview
POST /api/topics/<topic>/audio/scenes/<scene>/replace?filename=<name>
POST /api/topics/<topic>/audio/scenes/<scene>/approve
GET  /api/topics/<topic>/audio/revisions/<revision>/content
POST /api/topics/<topic>/audio/manifest
GET  /api/topics/<topic>/audio/final/content
```

Manual replacement is a binary upload. All other write endpoints use JSON.

## Tests And Optional Paid Smoke Test

Normal tests use deterministic mock audio and local fake HTTP responses. They
cover request mapping, retries, secret redaction, signatures, ffprobe mapping,
normalization, concatenation, cache behavior, manual replacement, approval
preservation, pronunciation, duration warnings, and manifest timing.

The real ElevenLabs smoke test is skipped unless all three variables are set:

```powershell
$env:TOYOUGEN_ELEVENLABS_SMOKE = "1"
$env:ELEVENLABS_API_KEY = "..."
$env:TOYOUGEN_ELEVENLABS_VOICE_ID = "..."
.\.venv\Scripts\python.exe -m pytest tests\test_audio_domain_provider.py -q
```

Enabling that test authorizes a small paid provider request. Never enable it in
ordinary local or CI test runs.
