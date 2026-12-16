# ToYouGen

ToYouGen is a local workspace for producing narrated videos. Start with a brief
and sources, edit and approve the outline and scripts, add narration and visuals,
then render a video and export a package with its inputs and revision history.
Repurpose Studio can turn approved project material into versioned digital
products and listing drafts.

## Run ToYouGen

Use the release archive or open a checkout of the matching release revision.
Extract the archive before running its commands. The first install needs Python
3.11 or newer and access to a Python package index. Python, a browser, and the
built-in mock text provider are sufficient for the first editorial walkthrough.
FFmpeg and ffprobe are needed for MP4 rendering.

### Windows 10 or 11

Open PowerShell in the extracted ToYouGen directory and run both commands.
The second opens your browser when the local server is ready.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -LegacyMode Skip
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

Open <http://127.0.0.1:8765/> if the browser stays closed. Use `-Port 8877` with
`start.ps1` if that port is in use, and then open <http://127.0.0.1:8877/>.
Run `stop.ps1` to stop the server. Projects are kept in `%LOCALAPPDATA%\ToYouGen`
by default. The release installation guide covers custom paths and legacy data.
[Windows release installation](docs/RELEASE_INSTALLATION.md)

### Linux or macOS source checkout

Run these commands from the source directory in a POSIX-compatible shell, then
open <http://127.0.0.1:8765/>. Use the same `TOYOUGEN_RUNTIME_ROOT` each time to
keep access to your projects. Press Ctrl+C in the terminal to stop the server.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
export TOYOUGEN_RUNTIME_ROOT="$PWD/../ToYouGen-data"
.venv/bin/python -m ui.operator_cli migrate
.venv/bin/python -m ui.app
```

The packaged Windows bootstrap and the manual source launch use the same local
browser workspace. macOS is a manual source path and is outside the Windows
bootstrap qualification.

## First review

1. If **Doctor** opens, select **Open Projects**. On a manual launch that skipped
   runtime initialization, complete **Back up and migrate** first.
2. Select **Create video project** and enter a title, a central question, and an
   audience. For example, use *How a bicycle hub works* and *Curious cyclists*.
3. Open **Write**, click **Generate** on **Outline**, and wait for the job.
   Edit the title, click **Save draft**, and then click **Approve**.
4. Open **History** under **Review** to see how generated and approved revisions
   are recorded. Reopening the browser preserves the project and revision history.

A fresh installation defaults to deterministic mock output. The walkthrough
needs no API key or separate model. The user guide covers the full path through scene
scripts, offline quality checks, media, and export. You can also use Help in the
application for the guided first-video workflow.
[First-video user guide](docs/BROWSER_MVP_FIRST_VIDEO.md)

## Architecture

- `ui/frontend/` renders the browser workspace and calls typed local HTTP routes
  in `ui/backend/`.
- `core/application/` owns generation, edits, approval, validation, render,
  export, and the optional Repurpose workflow. Supported production CLI commands
  delegate to the same services.
- `core/domain/` defines revisions, dependencies, and production contracts.
  `core/infrastructure/` persists them as local files with guarded paths.
- `core/production/` connects text providers and runs media processing. The
  older product pipeline under `core/pipeline/` is a compatibility surface.

The text provider can use an explicitly configured local model or a supported
remote service. Local quality reports compare claims with supplied evidence.
The architecture guides explain how the browser, providers, and stored revisions
connect. [Project map](docs/PROJECT_MAP.md) · [Production pipeline](docs/CANONICAL_PRODUCTION_PIPELINE.md)

---

## CLI Usage

The CLI is a supported adapter for automation and inspection. The browser is the
canonical daily production surface. All commands are executed from the project
root inside the virtual environment.

### Canonical Production Commands

These commands call the same application services used by typed local HTTP
routes:

```bash
python -m cli.main production inspect demo_topic
python -m cli.main production readiness demo_topic
python -m cli.main production render-plan demo_topic --request-json '{}'
python -m cli.main production export demo_topic --export-id export_001
```

The legacy `core.pipeline --product video/all` mock-media path and Tk UI are
deprecated. Their earliest removal is version `1.2.0`, not before 2026-12-01.

### Initialize a Topic

Creates a new topic input structure in `data/<topic_id>/` and registers it in the global `topics.yaml`.
The package is staged before publication; failed file or registry writes roll
back without replacing an existing topic. Registry updates use atomic file
replacement.

**What it creates**
- `data/<topic_id>/topic.yaml`
- `data/<topic_id>/config.yaml`
- `data/<topic_id>/context.txt`
- Updates `topics.yaml` with the topic metadata (title, status, optional niche)

#### Basic example

- Create a new topic with default settings:
```bash
python -m cli.main init demo_topic --title "Demo Topic"
```

- Create a topic with explicit status draft/approved/ready
```bash
python -m cli.main init human_readable --title "Human Readable Title" --status approved
```

- Create a topic with explicit status
```bash
python -m cli.main init chernobyl --title "Chernobyl Nuclear Disaster" --status approved --niche history
```

- Re-initialize an existing topic (overwrite files + overwrite registry entry)
```bash
python -m cli.main init demo_topic --title "Demo Topic" --status draft --overwrite
```

---

### List Available Topics

Displays all topics registered in topics.yaml with their current status.
Topics are registered explicitly via init_topic and stored in topics.yaml.

```bash
python -m cli.main list
```
Example output:

Available topics:
- test_topic   [approved] Test Topic
- napoleon     [draft   ] Napoleon Bonaparte

What this does:

- Reads topics.yaml
- Shows which topics exist
- Shows which topics are ready to run
- Does not itself change topic lifecycle state

---

### Set Topic Lifecycle Status

REAL initial runs require `approved` or `ready`. REAL resume/update operations
also accept `error` and `done`. Mock runs and dry runs do not require an
editorial lifecycle status.

```bash
python -m cli.main set-status demo_topic approved
```

The REAL run records the registry value as `topic_status_at_start` in
`pipeline_result.json` before changing the live status to `processing`.

---

### Run the Pipeline

The default product is the Text Factory boundary. New topics use a mock provider
configuration, so local deterministic runs must explicitly pass `--mock`:

Topic ids are validated before any filesystem access and may contain only
letters, digits, underscore, and hyphen. Required input files must be regular,
non-empty files with valid YAML metadata/configuration.

```bash
python -m cli.main run napoleon --mock
```

Select another product explicitly when needed:

```bash
python -m cli.main run chernobyl --mock --product etsy
```

- Stops pipeline execution on the first failure
```bash
python -m cli.main run demo_topic --mock --fail-fast
```

- Continue eligible later steps after a controlled failure
```bash
python -m cli.main run demo_topic --mock --no-fail-fast
```

- Validate a configured `local_http` real text run without executing steps
```bash
python -m cli.main run real_topic --product text --dry-run
```

What happens:

- Validates topic input files
- Processes the topic through all pipeline steps
- Writes all results into output/<topic_name>/
- Saves a full execution report as pipeline_result.json

Queue execution removes a topic from `data/queue.yaml` only after a successful,
non-empty pipeline run. Failed, rejected, and topic-locked runs remain queued.

---

### Run in Mock Mode

```bash
python -m cli.main run test_topic --mock
```

Why this exists:

- Fast local development
- No API keys required
- Safe testing of pipeline logic

---

### Manage Prompt Templates

The structured-text stages use immutable, versioned templates with separate
system and user sections. Topic overrides fall back to a selected global
revision and then to the built-in default.

```bash
python -m cli.main prompt list-stages
python -m cli.main prompt get demo_topic --stage outline
python -m cli.main prompt history demo_topic --stage outline
python -m cli.main prompt reset demo_topic --stage outline
```

Save, render, compare, select, and restore operations emit machine-readable
JSON. See [Versioned Prompt Management](docs/PROMPT_MANAGEMENT.md) for template
file schemas, variable validation rules, global presets, and storage paths.

---

### Regenerate One Artifact

Selective commands create immutable candidate revisions without changing the
current draft or approval:

```bash
python -m cli.main regenerate outline demo_topic --mock
python -m cli.main regenerate scene demo_topic --scene scene_002 --mock
python -m cli.main regenerate scene-script demo_topic --scene scene_002 --mock
python -m cli.main assemble demo_topic
python -m cli.main jobs list --topic demo_topic
```

Validation and fact-check commands target an exact artifact revision. See
[Selective Regeneration, Quality Reports, and Jobs](docs/SELECTIVE_REGENERATION.md)
for dependency, stale, polling, retry, and cancellation semantics. Production
media details are in the [Scene Audio Pipeline](docs/AUDIO_PIPELINE.md) and the
[Scene Visual and Thumbnail Pipeline](docs/VISUAL_PIPELINE.md). Final assembly
is documented in [Local Video Rendering](docs/VIDEO_RENDERING.md).

---

## Pipeline Output

After pipeline execution, all results are stored in:

```text
output/<topic_name>/
```
This directory represents a single, fully reproducible pipeline run.

### Typical output structure

```text
output/<topic_name>/
|-- facts.yaml
|-- outline.json
|-- scenes.json
|-- scene_scripts.json
|-- script.txt
|-- script_validation.json
|-- claims.json
|-- script_fact_report.json
|-- text_generation/
`-- pipeline_result.json
```

Etsy mock runs additionally produce `script.md`, `script.pdf`, and
`script.pdf.json`. Video mock runs add audio, images, video, shorts, and
metadata artifacts, including integrity sidecars such as `audio.json`,
`images/image.json`, `video.json`, and `shorts/shorts.json`.
---

### File descriptions

- **facts.yaml**  
  Structured list of validated facts extracted from the topic context.

- **script.txt**  
  Generated narration script (plain text).

- **outline.json**, **scenes.json**, **scene_scripts.json**
  Selected structured Text Factory documents.

- **script_validation.json**, **claims.json**, **script_fact_report.json**
  Script quality and offline fact-check artifacts.

- **text_generation/**
  Prompts, candidates, selected documents, and raw provider responses.

- **text_factory/prompts/rendered/**
  Immutable system/user/combined prompts used by each generation run.

- **script.md**, **script.pdf**, **script.pdf.json**
  Optional Etsy product outputs plus PDF integrity metadata.

- **audio.mp3**, **audio.json**, **images/**, **video.mp4**, **video.json**, **shorts/**
  Optional mock-only video product outputs in the current MVP. Collections
  include manifests such as `images/image.json` and `shorts/shorts.json`.

- **metadata.json**
  Optional video publishing metadata generated from the current script and video.

- **pipeline_result.json**  
  Full execution report containing step statuses, durations, errors, and artifacts.

---

### Mock Mode

Mock mode is intended for local development and testing.

- No external APIs are called
- No API keys are required
- Outputs are generated as placeholders
- Execution is fast and deterministic

---

## Testing

Provider setup, local evidence, and the deterministic quality policy are
documented in
[Text provider, sources, and content quality](docs/TEXT_PROVIDER_SOURCES_AND_QUALITY.md).
Endpoint privacy, protected secrets, qualification, and estimate provenance are
documented in
[Provider Security, Qualification, and Costs](docs/PROVIDER_SECURITY_AND_COSTS.md).

Testing in ToYouGen focuses on **core domain logic, CLI behavior, and local
provider contracts**. It never calls a production external API.
The goal is to ensure that the system behaves **predictably, deterministically, and safely** as it evolves.

The project deliberately avoids over-engineered testing frameworks and instead emphasizes
**clear, readable, and maintainable tests**.

---

### What Is Covered

Automated tests cover the most critical parts of the system:

#### Topic Registry
- Registering new topics
- Updating topic status
- Preventing accidental overwrites
- Determining whether a topic is runnable based on its lifecycle state

#### Topic Initialization
- Creating topic directory structure
- Generating required input files
- Registering topics in the global registry
- Validating overwrite behavior

#### CLI Behavior
- `--list` command output
- Correct handling of `SystemExit`
- Argument parsing behavior
- Separation between CLI layer and core logic

#### Pipeline Decision Logic
- Whether a topic is allowed to run
- Status-based execution rules
- Controlled failure behavior

#### Running Tests
- Run the full test suite with:
```bash 
pytest
```

- Run the Text Factory mock smoke workflow from PowerShell:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/smoke.ps1
```

The smoke workflow recreates the `smoke_test` topic. Pass `-Topic <id>` to use
a different disposable topic id.

---

## Future Plans

Planned improvements include:

- Real API integrations (LLM, TTS, Image generation)
- Configurable pipeline execution per topic
- Topic lifecycle management (draft → approved → done)
- Better CLI UX and commands
- Multi-user authentication and remote browser deployment
- CI-friendly execution and reporting
- Commercial-grade production readiness










