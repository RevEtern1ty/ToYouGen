# ToYouGen

ToYouGen is a local-first content production workspace written in Python.
Its canonical production graph is shared by the browser workspace and supported
CLI adapters, with versioned artifacts from research through final delivery.

The project is intentionally built **as a real engineering system**, not a demo script.

---

## Table of Contents

1. [Project Goals](#project-goals)
2. [Current Status](#current-status)
3. [Key Features](#key-features)
4. [Architecture Overview](#architecture-overview)
5. [Project Structure](#project-structure)
6. [Pipeline Flow](#pipeline-flow)
7. [Getting Started](#getting-started)
8. [CLI Usage](#cli-usage)
9. [Pipeline Output](#pipeline-output)
10. [Mock Mode](#mock-mode)
11. [Testing](#testing)
12. [Future Plans](#future-plans)

---

## Project Goals

This project is developed with **three clear purposes**:

1. **Skill Development**
   - Deepen understanding of Python as a language
   - Practice clean architecture, error handling, and data flow
   - Build experience with pipeline orchestration and CLI tooling

2. **Portfolio Project**
   - Serve as a technical project for potential employers
   - Demonstrate ability to design maintainable, extensible systems
   - Show real-world engineering decisions (artifacts, results, observability)

3. **Commercial Foundation**
   - Act as a base for a future content-production toolchain
   - Target use cases:
     - YouTube content generation
     - Etsy / digital store automation
   - Designed to evolve into a production-ready system

---

## Current Status

 **The project is under active development**

- The canonical browser/application production graph is implemented and stable
- Mock execution mode is fully supported
- Production text generation separates loopback local HTTP, consent-bound
  remote HTTPS, and OpenAI Responses providers
- Windows DPAPI secret protection, explicit provider qualification state, and
  versioned price provenance
- Legacy mock media and Tk surfaces are deprecated with an explicit migration window

---

## Key Features

- Browser workspace with supported CLI production adapters
- Topic-based pipeline processing
- Deterministic pipeline order
- Modular production steps
- Unified step interface
- Topic registry with lifecycle states
- Mock execution mode
- Structured pipeline artifacts
- Versioned global and per-topic prompt templates
- Artifact-level regeneration with explicit downstream stale state
- Hash-bound validation and fact-check reports
- Managed local sources and revision-bound content-quality reports
- Versioned scene TTS with mock, manual, and ElevenLabs provider paths
- Versioned scene visuals, manual image/video import, and thumbnail approval
- Deterministic local FFmpeg rendering with resumable jobs and media validation
- Local-first Repurpose Studio with traceable project knowledge, versioned product
  recipes, print rendering, Etsy listing drafts, immutable exports, and bundles
- Persistent local generation jobs for HTTP polling
- Full pipeline execution report in JSON
- Controlled and observable error handling
- Isolated and reproducible tests

Repurpose Studio is an optional post-production workspace; it does not add a gate to
the canonical video workflow. See the [Repurpose Studio overview](docs/REPURPOSE_STUDIO.md)
and [user guide](docs/REPURPOSE_USER_GUIDE.md).

---

## Architecture Overview

ToYouGen is structured around a **pipeline orchestration model**.

### Core ideas

Each pipeline step:
- Performs a single responsibility
- Accepts a common input signature
- Returns structured artifacts
- Reports execution metadata
- Can succeed or fail independently

The pipeline itself:
- Controls execution order
- Collects results
- Persists execution data
- Remains independent from step implementation details

This design makes the system:
- Easy to debug
- Easy to extend
- Ready for UI / CI integration

---

## Project Structure

```text

ToYouGen/
│
├── cli/                    # CLI entry points
│   ├── main.py             # Run pipeline
│   └── init_topic.py       # Initialize new topic
│
├── core/
│   ├── pipeline/           # Pipeline orchestration
│   │   ├── pipeline.py
│   │   └── result.py
│   │
│   ├── production/         # Pipeline steps
│   │   ├── validate_topic.py
│   │   ├── fact_check.py
│   │   ├── generate_outline.py
│   │   ├── generate_scenes.py
│   │   ├── generate_scene_scripts.py
│   │   ├── assemble_script.py
│   │   ├── tts_generate.py
│   │   ├── generate_images.py
│   │   ├── generate_pdf.py
│   │   └── generate_markdown.py
│   │
│   └── paths.py            # Centralized path management
│
├── data/                   # Topic input data
│   └── <topic_name>/
│
├── output/                 # Pipeline results
│   └── <topic_name>/
│
├── exceptions/             # Custom exception hierarchy
├── utils/                  # Logging, helpers
├── topics.example.yaml     # Empty local-registry template
├── topics.yaml             # Local registry created at runtime
├── requirements.txt
└── README.md

```
---

## Pipeline Flow

Pipeline execution follows a strict, deterministic order.
Each step is executed sequentially and recorded in the pipeline result.

### Execution Order

1. `validate_topic`  
   Verifies that the topic input structure is complete and valid.

2. `fact_check`  
   Parses and validates factual statements from the topic context.

3. `generate_outline`
   Builds a structured outline from topic context and validated facts.

4. `generate_scenes`
   Converts the outline into a structured scene plan.

5. `generate_scene_scripts`
   Generates narration for each planned scene.

6. `assemble_script` / `validate_script` / `fact_check_script`
   Assembles and validates the final text artifact and checks its claims against
   the offline topic evidence.

7. Product-specific steps

   - `text` stops after the validated and offline-checked script artifacts.
   - `etsy` adds Markdown and PDF outputs.
   - `video` adds mock-only audio, images, video, shorts, and metadata.
   - `all` runs both document and video product steps.

`text` is the default product and the only boundary that can use the configured
local HTTP text provider without entering mock-only asset steps.

8. `tts_generate` (`video` / `all` only)
   Converts the generated script into audio narration.

9. `generate_images` (`video` / `all` only)
   Generates one image per script segment.

10. Remaining product steps
    Video runs video/shorts/metadata steps; Etsy runs Markdown/PDF steps.

The legacy CLI video product still uses its deterministic mock asset steps.
The browser **Audio**, **Visuals**, and **Render** workspaces are separate
production workflows.
Audio supports mock generation, manual import, and ElevenLabs TTS. Visuals
supports editable prompts, immutable image/video import, deterministic mock
generation, an optional loopback local HTTP image adapter, scene coverage,
thumbnail approval, and license-aware export. Render assembles approved
revision-bound media locally with FFmpeg, generates SRT subtitles, validates
the final H.264/AAC MP4 with ffprobe, and adds a valid current video to export.
The legacy CLI image, video, and shorts steps remain mock-only.

Pipeline mode and provider selection are strict. `--mock` always selects the
deterministic mock provider. A run without `--mock` is `REAL` and requires
`script.generation.provider: local_http`; `provider: mock` is rejected during
preflight before any topic status or output is written. Products `video` and
`all` are also rejected during real-mode preflight while their asset adapters
remain mock-only. The selected provider is persisted as `text_provider` in
`pipeline_result.json`.

`script.generation` is the only supported text-provider configuration section.
The obsolete top-level `text` section is rejected with a migration error, as are
other unknown top-level generation config sections.

The only config loader is
`core/application/config/generation_config_loader.py`. It merges typed defaults,
`core/config/app.yaml`, optional `core/config/app.local.yaml`, and finally
`data/<topic>/config.yaml`. The obsolete repository-root `config.yaml` is not a
supported config source.

The test suite exercises the complete `REAL` text pipeline through an ephemeral
loopback HTTP server, including request envelopes and persisted raw responses.
This verifies the local HTTP adapter contract without calling an external model;
it does not measure model quality or prove a configured external endpoint is
available.

---

### Step Behavior

Each pipeline step:

- Can succeed or fail independently
- Produces structured artifacts (files, metadata)
- Reports execution time and status
- Is recorded in the pipeline result

A failure in one step does not necessarily stop the entire pipeline
(depending on `fail_fast` configuration).
Without a CLI override, `pipeline.fail_fast` from the effective config is used.
`--fail-fast` forces stop-on-error and `--no-fail-fast` allows independent later
steps to continue when their own requirements are available.
Both modes persist the partial `pipeline_result.json`; a failed run leaves the
topic in `error`, never silently in `processing`.

---

## Getting Started

For the release-candidate Windows workflow, use
[Release Installation](docs/RELEASE_INSTALLATION.md),
[Release Update](docs/RELEASE_UPDATE.md), and
[Release Backup](docs/RELEASE_BACKUP.md). For the legacy development launcher,
use [Windows Installation](docs/INSTALLATION_WINDOWS.md) and the
[Daily Operator Guide](docs/DAILY_OPERATOR_GUIDE.md). The local launchers handle
setup, duplicate-safe startup, health checks, and graceful shutdown.

### Requirements

- Python **3.11+**
- Git
- Windows / Linux / macOS
- (Recommended) Terminal or PowerShell
- (Recommended) PyCharm

### Clone the Repository

This is the easiest way to get the project running when reviewing the code.

#### PyCharm

- Open the IDE
- On the Welcome screen (or via **File → New → Project from Version Control**), choose **Clone Repository**
- Select **Repository URL**
- Make sure **Version control** is set to `Git`
- Paste the repository URL into the **URL** field

```bash
git clone https://github.com/RevEtern1ty/ToYouGen.git
cd ToYouGen
```

### Create Virtual Environment

- Windows (PowerShell)
```bash
python -m venv .venv
.venv\Scripts\activate

```

- Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

Verify the interpreter, required distributions, and PDF namespace:

```bash
python -m cli.main doctor
```

If `doctor` reports legacy `fpdf`, do not install it alongside `fpdf2`. In an
otherwise healthy environment, remove and restore the shared namespace with:

```bash
python -m pip uninstall --yes fpdf
python -m pip install --force-reinstall "fpdf2>=2.8.6" "Pillow>=10.0"
```

If the virtual environment points to a Python installation that was moved or
removed, create a new venv with an available Python and reinstall
`requirements.txt`; a venv is not portable across interpreter installations.

On Windows, verify the project virtual environment before running the CLI or UI:

```powershell
.\.venv\Scripts\python.exe -c "import yaml; print('yaml ok')"
.\.venv\Scripts\python.exe -m cli.main doctor
.\.venv\Scripts\python.exe -m cli.main list
.\.venv\Scripts\python.exe -m ui.app
```

## Browser Workspace

The local browser workspace is the canonical production surface for the full
first-video editorial flow. Supported CLI commands use the same application
services and versioned artifact storage:

```powershell
.\.venv\Scripts\python.exe -m ui.app --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/`. The workspace supports project and context
management, versioned prompts, outline and scene editing, scene scripts, final
assembly, revision history, quality jobs, safe manual media imports, publishing
readiness, local video rendering, and deterministic export packages.

Its seven-stage Project-to-Deliver navigation is derived from persisted backend
evidence. It progressively reveals advanced screens, reports blockers without
inventing local completion state, guides first-run schema preparation, and uses
visibility-aware job refresh intervals.

Browser writes call application services directly through typed local HTTP
routes. They do not construct or execute CLI subprocesses. Text and prompt
writes use content hashes for compare-and-swap conflict protection; approval is
always a separate action. Generation and quality work is persisted as jobs and
survives a browser reload.

See [Browser MVP and first-video export](docs/BROWSER_MVP_FIRST_VIDEO.md) for
the operator workflow, API groups, asset validation, readiness rules, package
layout, and current limitations.
See [Local Video Rendering](docs/VIDEO_RENDERING.md) for FFmpeg setup, render
profiles, subtitles, job recovery, validation, and final-video export.
See [Canonical Production Pipeline](docs/CANONICAL_PRODUCTION_PIPELINE.md) for
the command schema, effective-spec contract, dependency rules, and legacy
migration dates.
See [Workflow UX Contract](docs/WORKFLOW_UX_CONTRACT.md) for the stage-state
machine, progressive navigation, first-run, polling, responsive, and
accessibility contracts.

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










