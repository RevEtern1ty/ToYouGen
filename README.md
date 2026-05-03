# ToYouGen

ToYouGen is a CLI-based content generation pipeline written in Python.  
It is designed as a modular, observable, and extensible system for generating multimedia content from structured topics.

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

- Core pipeline is implemented and stable
- Mock execution mode is fully supported
- Real integrations are planned but not yet implemented
- Architecture is intentionally prepared for future extensions

---

## Key Features

- CLI-based execution
- Topic-based pipeline processing
- Deterministic pipeline order
- Modular production steps
- Unified step interface
- Topic registry with lifecycle states
- Mock execution mode
- Structured pipeline artifacts
- Full pipeline execution report in JSON
- Controlled and observable error handling
- Isolated and reproducible tests

---

## Architecture Overview

ToYouGen is structured around a **pipeline orchestration model**.

### Core ideas

Each pipeline step:
- Performs a single responsibility
- Accepts a common input signature
- Returns structured artifacts
- Reports execution metadata
- Сan succeed or fail independently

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
│   │   ├── generate_text.py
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
├── topics.yaml             # Topic registry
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

3. `generate_text`  
   Generates a narration script based on validated facts.

4. `tts_generate`  
   Converts the generated script into audio narration.

5. `generate_images`  
   Generates one image per script segment.

6. `generate_pdf`  
   Creates a printable PDF document from the script.

7. `generate_markdown`  
   Produces a Markdown version of the generated content.

---

### Step Behavior

Each pipeline step:

- Can succeed or fail independently
- Produces structured artifacts (files, metadata)
- Reports execution time and status
- Is recorded in the pipeline result

A failure in one step does not necessarily stop the entire pipeline
(depending on `fail_fast` configuration).
Without --fail-fast, steps are executed independently and may succeed even if previous steps failed.

---

## Getting Started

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

On Windows, verify the project virtual environment before running the CLI or UI:

```powershell
.\.venv\Scripts\python.exe -c "import yaml; print('yaml ok')"
.\.venv\Scripts\python.exe -m cli.main list
.\.venv\Scripts\python.exe -m ui.app
```
---

## CLI Usage

The project is operated via a command-line interface (CLI).
All commands are executed from the project root inside the virtual environment.

### Initialize a Topic

Creates a new topic input structure in `data/<topic_id>/` and registers it in the global `topics.yaml`.

**What it creates**
- `data/<topic_id>/topic.yaml`
- `data/<topic_id>/config.yaml`
- `data/<topic_id>/context.txt`
- Updates `topics.yaml` with the topic metadata (title, status, optional niche)

#### Basic example

- Create a new topic with default settings:
```bash
python -m cli.init_topic demo_topic --title "Demo Topic"
```

- Create a topic with explicit status draft/approved/ready
```bash
python -m cli.init_topic human_readable --title "Human Readable Title" --status approved
```

- Create a topic with explicit status
```bash
python -m cli.init_topic chernobyl --title "Chernobyl Nuclear Disaster" --status approved --niche history
```

- Re-initialize an existing topic (overwrite files + overwrite registry entry)
```bash
python -m cli.init_topic demo_topic --title "Demo Topic " --status draft --overwrite
```

---

### List Available Topics

Displays all topics registered in topics.yaml with their current status.
Topics are registered explicitly via init_topic and stored in topics.yaml.

```bash
python -m cli.main --list
```
Example output:

Available topics:
- test_topic   [approved] Test Topic
- napoleon     [draft   ] Napoleon Bonaparte

What this does:

- Reads topics.yaml
- Shows which topics exist
- Shows which topics are ready to run
- Helps avoid running incomplete or draft topics by accident

---

### Run the Pipeline

- python -m cli.main <topic_name>

Example:
```bash
python -m cli.main napoleon
```
- Run pipeline in mock mode (recommended for local testing)
```bash
python -m cli.main chernobyl --mock
```

- Stops pipeline execution on the first failure
```bash
python -m cli.main demo_topic --mock --fail-fast
```

What happens:

- Validates topic input files
- Processes the topic through all pipeline steps
- Writes all results into output/<topic_name>/
- Saves a full execution report as pipeline_result.json

---

### Run in Mock Mode

- python -m cli.main test_topic --mock

Why this exists:

- Fast local development
- No API keys required
- Safe testing of pipeline logic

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
├── facts.yaml
├── script.txt
├── script.md
├── script.pdf
├── audio.mp3
├── images/
│ ├── image_01.png
│ ├── image_02.png
│ └── image.json
└── pipeline_result.json
```
---

### File descriptions

- **facts.yaml**  
  Structured list of validated facts extracted from the topic context.

- **script.txt**  
  Generated narration script (plain text).

- **script.md**  
  Markdown version of the generated script.

- **script.pdf**  
  Printable PDF generated from the script.

- **audio.mp3**  
  Text-to-speech narration (mock or real).

- **images/**  
  One generated image per script segment, plus metadata.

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

Testing in ToYouGen focuses on **core domain logic and CLI behavior**, not on external integrations.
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

---

## Future Plans

Planned improvements include:

- Real API integrations (LLM, TTS, Image generation)
- Configurable pipeline execution per topic
- Topic lifecycle management (draft → approved → done)
- Better CLI UX and commands
- Optional web or UI interface
- CI-friendly execution and reporting
- Commercial-grade production readiness










