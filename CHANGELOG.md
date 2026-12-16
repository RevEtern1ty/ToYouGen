# Changelog

All material ToYouGen changes are documented here. Versions follow Semantic
Versioning and this document follows Keep a Changelog.

## [Unreleased]

### Added

- A separate demo opens an editable bicycle project with local example notes.
  Windows, Docker Compose and uv launch the same browser workspace.
- First-visit checks cover browser approval, persistence, installation from
  Windows wheels and a real video export with verified file hashes.

### Fixed

- Mock scene scripts use the matching outline points, without repeating
  instructions as narration. Providers close HTTP errors after reading them.
- Updated the dependency lock and verified the reference pricing catalog.

## [1.0.0-rc.3] - 2026-12-16

### Added

- Project, revision, job, prompt, quality and export commands now use the
  production workspace. A separate importer copies earlier Text Factory
  projects into a new runtime and keeps the original files intact.
- Portable topic packages use verified backups. Restoring to a different
  project ID copies inputs and clears generated state.
- The CLI guide includes a local walkthrough and a bounded batch example.

### Fixed

- Querying jobs leaves active workers running. Controlled failures keep their
  exit codes and JSON responses stay separate from console diagnostics.
- The batch runner and its preview honor the requested step range for a
  single topic or a cluster. Completed automatic resumes have no work.
- CLI video exports enforce the same readiness checks as the browser.

## [1.0.0-rc.2] - 2026-12-11

### Fixed

- The package CI builds and verifies the tracked release without a preinstalled
  `.venv`, then installs and starts the extracted archive in a separate runtime.
- An existing browser workspace reopens on reload. Approval prompts the editor
  to save any in-progress edits first. Per-scene script approval also works
  before the remaining scene scripts exist.
- The local launcher reports address and port failures and supports IPv6
  loopback. Portable artifact lock paths are normalized before validation.
- The release archive excludes internal audit evidence and working instructions.
  Updates validate the same dependency checksum as fresh installs.

### Added

- A project-scoped Repurpose Studio for deriving traceable knowledge from approved
  ToYouGen artifacts and turning it into versioned digital products.
- Versioned card, poster, document, activity, and bundle recipes; five tokenized
  design presets; deterministic A4, US Letter, individual-card, and preview renders.
- An offline Etsy marketplace profile with editable listing drafts, validation,
  immutable customer ZIPs, separated internal provenance, and browser downloads.
- EN/RU product workflow, resumable first-use guide, and Help Center coverage for
  knowledge, recommendations, products, rights, print quality, exports, and stale data.

### Security

- Python 3.11 or newer and updated Pillow and fpdf2 versions are required for
  installation, updates, and environment diagnostics.
- Fail-closed factual, rights, stale-revision, cross-project, path-containment, image
  signature, decompression-bomb, and effective-DPI checks for product publication.

### Compatibility

- Existing `--product etsy` and `--product all` CLI behavior remains unchanged; the
  historical Markdown/PDF producers are retained as legacy compatibility adapters.
- Step 21 projects require no destructive migration because Repurpose data uses an
  additive, self-versioned project namespace.

### Verified

- Complete local browser journey at 1280x720 and 390x844, including persistence,
  immutable revision history, stale propagation, rebuild, ZIP download, EN/RU,
  keyboard focus, long titles, and responsive layout.
- Full repository suite: 798 passed and 5 skipped on 2026-08-22.

## [1.0.0-rc.1] - 2026-08-08

### Added

- Complete local browser workspace for projects, text revisions, editorial
  quality, audio, visuals, FFmpeg rendering, export, backup, and recovery.
- Explicit Windows source-bootstrap delivery with `install.ps1`, `update.ps1`,
  `start.ps1`, `stop.ps1`, `doctor.ps1`, `backup.ps1`, `restore.ps1`, and
  `uninstall.ps1`.
- Managed runtime root under `%LOCALAPPDATA%\ToYouGen`, with separate
  configuration, secrets, projects, outputs, exports, cache, logs, and backups.
- Application and data-schema versioning, idempotent migrations, and refusal to
  open data written by a newer incompatible release.
- Rotating application logs, per-job logs, secret redaction, Doctor diagnostics,
  and a local support bundle.
- Story planning with promise/payoff checks, a fourteen-dimension editorial
  rubric, source anchors, manual review, visual-event cadence and diversity
  metrics, and title/thumbnail promise alignment.
- Bounded histories and asset pagination, cross-tab job-poll coordination, and
  representative scale fixtures for large projects and one-hour render plans.
- Deterministic release ZIP with a source revision, delivery contract, per-file
  SHA-256 manifest, and archive checksum.

### Changed

- The release artifact is unambiguously named
  `ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip`.
- A fresh install requires Python 3.10 or newer and internet access to a Python
  package index. Python, a wheelhouse, FFmpeg, and ffprobe are not embedded.
- The dependency lock is pinned to exact versions and protected by
  `requirements-lock.sha256` before installation.
- Project summaries and workspace payloads use bounded, cached metadata paths
  so large histories do not dominate normal navigation.

### Security

- The browser API is loopback-only and same-origin, validates Host and Origin,
  enforces strict JSON contracts, and emits CSP and defensive headers.
- Backup and restore stream data and reject traversal, symlinks, junctions,
  reparse points, excessive expansion ratios, and invalid checksums.
- Start and stop verify process ownership and health before acting on a recorded
  PID.
- Update refuses a dirty tracked checkout and creates a verified backup before
  source or dependency changes.

### Verified

- Unit, integration, browser-contract, scale, security, backup/restore, and
  release-package coverage without paid provider calls.
- Real local FFmpeg render and export paths where the tool pair is available.
- Installation, launcher, Doctor, backup/restore, update simulation, and data-
  preserving uninstall on Windows paths containing spaces.
- Read-only reanalysis of the preserved first-video project; the historical
  video remains technically valid, while current content-quality and fact-check
  gates require a new editorial revision before publication.
