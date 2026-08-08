# Changelog

All material ToYouGen changes are documented here. Versions follow Semantic
Versioning and this document follows Keep a Changelog.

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
