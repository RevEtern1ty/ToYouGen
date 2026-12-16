# Scene Visual and Thumbnail Pipeline

The Visuals workspace manages production media against stable scene IDs. Manual
image and video import is a first-class path; local generation is optional and
the workflow never requires a paid image service.

## Production sequence

1. Approve the final script and every active scene script.
2. Open **Visuals** and generate prompt drafts for all scenes, or select scenes
   before generating.
3. Edit and preview the structured prompt fields. Saving creates a new prompt
   revision and preserves the previous revision.
4. Generate a local placeholder or import an owned/licensed image or video into
   a scene slot.
5. Review the signature, resolution, aspect-ratio, duplicate, transparency, and
   license diagnostics.
6. Approve the chosen revision for each required `primary` slot. Optional
   `secondary`, `detail`, and `transition` slots can remain empty for the MVP.
7. Generate or import a 16:9 thumbnail, review the title-safe bounds, and
   approve it.
8. Build the visual asset manifest. Export then includes immutable originals,
   previews, slot mapping, checksums, and license metadata.

Replacing an asset creates a child revision. The prior approved pointer remains
unchanged until the operator explicitly approves the replacement. **Remove from
slot** clears only the active pointer; it never deletes revision history. An
approved asset requires a separate confirmation before it can be detached.

## Prompt contract

Each `VisualPromptRevision` is bound to one approved scene-script revision and
stores:

- scene description, subject, and environment;
- composition, camera, and lighting;
- style, channel preset, and consistency notes;
- aspect ratio and negative prompt;
- provider, model, and optional seed;
- parent revision, author, and creation time.

The preview is a transparent rendering of these fields. It does not call a
provider and does not claim to evaluate artistic quality.

## Slots and coverage

Every active scene exposes four stable slots:

| Slot | MVP requirement | Typical use |
| --- | --- | --- |
| `primary` | required | Main scene visual |
| `secondary` | optional | Alternate angle or supporting visual |
| `detail` | optional | Close-up, diagram, or evidence detail |
| `transition` | optional | Short bridge clip or transition image |

Coverage is ready only when every active scene has a valid, non-stale approved
`primary` revision. A revision becomes stale when its bound approved scene
script changes.

## Manual import and validation

Supported images are PNG, JPEG, and WebP. Supported clips are MP4, MOV, and
WebM. The original bytes are written once and never normalized destructively.
A separate 640x360 PNG preview is generated for the UI and export package.

Validation rejects:

- empty files, path-bearing filenames, unsupported extensions, and unsafe
  paths;
- mismatched signatures and corrupt image or video content;
- images above 50 MiB and videos above 500 MiB;
- inactive scene IDs;
- thumbnails that are not approximately 16:9 or are below 1280x720.

Validation warns about:

- scene visuals below 1280x720;
- duplicate SHA-256 content;
- alpha/transparency;
- missing license or usage notes;
- thumbnails above the 2 MiB delivery guideline.

Video import uses `ffprobe` to read dimensions and duration. The file is
rejected when metadata cannot be read. The preview is a local metadata card, so
an FFmpeg frame extraction is not required for safe import.

## Consistency checks

The workspace exposes checks for missing coverage, inconsistent active aspect
ratios, duplicate content hashes, repeated rendered prompts, low resolution,
and missing license notes. The style check compares prompt style labels only;
it is explicitly marked as a heuristic and is not an automated artistic
judgment.

## Thumbnail

A `ThumbnailRevision` has its own prompt, source metadata, checksum, immutable
original, preview, title-safe rectangle, validation, approval, and history. The
default title-safe rectangle is:

```json
{"left": 0.08, "top": 0.08, "right": 0.92, "bottom": 0.92}
```

The workspace is intentionally not a full graphic-design editor. Compose final
typography in a dedicated tool when necessary, then import the result as a new
thumbnail revision.

## Providers

`mock` creates deterministic, valid 1280x720 PNG placeholders locally. It is
safe for tests and rehearsals but should be replaced when publication needs
finished artwork.

`local_http` is an optional production adapter for a locally hosted image
service. Set a loopback-only endpoint before launching ToYouGen:

```powershell
$env:TOYOUGEN_VISUAL_ENDPOINT = "http://127.0.0.1:8188/generate"
```

The adapter posts structured JSON and accepts either direct PNG/JPEG/WebP bytes
or JSON containing `image_base64`. Redirect destinations are checked again and
must remain loopback. No provider request is made by default.

The opt-in smoke test is disabled during normal test runs:

```powershell
$env:TOYOUGEN_VISUAL_PROVIDER_SMOKE = "1"
$env:TOYOUGEN_VISUAL_ENDPOINT = "http://127.0.0.1:8188/generate"
.venv\Scripts\python.exe -m pytest -q tests\test_visual_workflow.py
```

## Storage and export

Runtime revisions live under:

```text
output/<topic>/text_factory/visuals/
  prompts/<scene>/<prompt_revision>/prompt.json
  revisions/<scene>/<slot>/<asset_revision>/
    original.<ext>
    preview.png
    revision.json
  thumbnails/<thumbnail_revision>/
    original.<ext>
    preview.png
    revision.json
  validation/<revision>.json
  index.json
  manifest.json
```

The first-video export contains `visuals/visual_asset_manifest.json`,
`visuals/licenses.json`, approved originals and previews under scene/slot
directories, and the approved thumbnail when present. Export readiness accepts
the versioned manifest while keeping the legacy manual-asset path compatible.
