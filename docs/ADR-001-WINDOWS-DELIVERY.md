# ADR-001: Windows Source Bootstrap for 1.0.0-rc.1

Status: Accepted

Decision date: 2026-08-08

Decision owner: ToYouGen release engineering

Applies to: `1.0.0-rc.1`

## Context

ToYouGen is a local Windows web application with Python dependencies, external
provider adapters, and an FFmpeg/ffprobe media pipeline. The release must be
reproducible, diagnosable, safe for user data, and honest about prerequisites.
The existing archive contained tracked source and bootstrap scripts but could
be mistaken for an offline installer.

Only one delivery model may be presented for this release candidate.

## Options considered

| Concern | Windows source bootstrap | Offline Windows bundle |
|---|---|---|
| Python | Operator installs supported 64-bit Python | Embedded and maintained by release owner |
| Python packages | Downloaded from a configured package index | Signed or verified wheelhouse included |
| FFmpeg | Installed separately or selected in Settings | FFmpeg and ffprobe included |
| Install network | Required for a fresh dependency install | Not required |
| Package size | Small | Materially larger |
| Diagnostics | Native Python files and environment are visible | Bundled runtime needs additional tooling |
| Licenses | Application dependencies; external FFmpeg boundary | Python, wheels, FFmpeg, and redistribution review |
| Updates | Source update plus pinned dependency sync | Bundle replacement and user-data migration |
| Signing | Archive checksum; future publisher signature | Archive and executable signature strategy required |

## Decision

`1.0.0-rc.1` uses exactly one model: `windows-source-bootstrap`.

The deliverable is named
`ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip`. It is not an offline
installer or portable application bundle. The release manifest and
`release.json` state that:

- Python is not embedded;
- a wheelhouse is not embedded;
- FFmpeg and ffprobe are not embedded;
- internet access to a Python package index is required for a fresh install;
- offline installation is not supported by this artifact.

No second ambiguous Windows package is produced for this release candidate.

## Source-bootstrap contract

### Prerequisites

- Windows 10 or 11;
- 64-bit Python 3.10 or newer;
- internet access to the operator's configured Python package index during a
  fresh dependency install;
- Git only when source update through `update.ps1` is required;
- a compatible FFmpeg and ffprobe pair for media rendering;
- sufficient storage for source media, outputs, exports, and verified backups.

`install.ps1` validates the Python version and verifies
`requirements-lock.txt` against `requirements-lock.sha256` before invoking
pip. Dependencies are pinned to exact versions. The release manifest hashes
both files and every other tracked member. Downloaded-wheel hashes are not
currently pinned because the bootstrap supports the package index's compatible
Windows artifacts rather than shipping a reviewed wheelhouse. An offline
bundle must use a complete hash-pinned wheelhouse.

### Offline behavior

If the package index cannot be reached, installation exits nonzero and states
that the artifact requires network/index access and is not an offline bundle.
The operator should verify proxy, TLS, and index configuration and review the
managed `logs/install.log`. Skipping dependencies is supported only for an
already qualified environment; Doctor still validates the result.

### FFmpeg boundary

The archive does not redistribute FFmpeg. Doctor and all media workflows use
the central resolver. The operator must install a compatible pair or select an
explicit `ffmpeg.exe`; `ffprobe.exe` must be available from the same tool set.
Media production remains blocked when the pair is missing or invalid.

### Support boundary

Supported:

- the verified source archive and checksum;
- the documented Windows scripts;
- the managed runtime layout;
- CPython 3.10 or newer versions covered by the test matrix;
- exact dependencies in `requirements-lock.txt`;
- loopback single-user operation;
- explicit external FFmpeg and configured providers.

Not supported:

- offline installation from this archive;
- arbitrary dependency versions;
- copied virtual environments from another machine;
- remote or multi-user server exposure;
- unreviewed FFmpeg redistribution;
- modified or dirty source presented as a qualified package;
- live-provider qualification without explicit authorization and credentials.

## Build and provenance

`build_release.ps1` and `scripts/build_release.py` refuse a dirty tracked
revision. The deterministic archive includes only tracked files plus a release
manifest with the source revision, intended tag, delivery contract, and
per-file SHA-256 values. A sibling `.sha256` file identifies the archive.

The intended tag is `v1.0.0-rc.1`. This ADR does not authorize creating or
pushing the tag. The prepared command is:

```powershell
git tag -a v1.0.0-rc.1 -m "ToYouGen 1.0.0-rc.1 Windows source bootstrap"
```

Run it only after explicit release authorization and qualification approval.

## Consequences

The artifact remains small and diagnosable, and install failures are visible.
A fully offline first install is deliberately unavailable. A future offline
bundle is a separate product decision and must include embedded Python, a
complete wheelhouse, FFmpeg/ffprobe, license records, checksums, update and
rollback design, and an Authenticode or equivalent signature strategy.

## Reconsideration trigger

Revisit this decision only when a supported audience requires offline install
and the project can continuously qualify the embedded runtime, wheelhouse,
media binaries, licenses, signatures, and upgrades on clean Windows machines.
