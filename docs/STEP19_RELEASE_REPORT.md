# Step 19: Local Windows Release Candidate

## Outcome

Step 19 established the local Windows lifecycle: managed installation, launch,
health checks, safe stop, update, backup/restore, data-preserving uninstall,
diagnostic logs, schema compatibility, and deterministic packaging.

Phase 7 later made the delivery contract unambiguous. `1.0.0-rc.1` uses exactly
one model, `windows-source-bootstrap`; it is not an offline or portable bundle.
The controlling decision is `ADR-001-WINDOWS-DELIVERY.md`.

## Delivery decision

| Model | Decision | Reason |
|---|---|---|
| Windows source bootstrap | selected | Transparent Python, FFmpeg, and provider diagnostics; exact source provenance; simple repair and update |
| Portable or offline folder | not shipped | Would require embedded Python, complete wheelhouse, FFmpeg redistribution, license/signing work, and a separate update contract |

The selected package requires 64-bit Python 3.10 or newer and internet access to
a configured Python package index for a fresh install. Git is required only for
source update. FFmpeg and ffprobe are external. Python, wheels, and media tools
are not embedded.

## Managed runtime layout

The default runtime is `%LOCALAPPDATA%\ToYouGen`. A custom absolute data root is
supported. The launcher sets `TOYOUGEN_RUNTIME_ROOT` only for its child process
and does not modify the user or machine environment.

The runtime separates configuration, secrets, projects, generated outputs,
exports, cache, rotating logs, job logs, backups, process identity, and schema
markers. Without `TOYOUGEN_RUNTIME_ROOT`, the development layout remains
available. Link-like roots and unsafe ownership boundaries are rejected.

## Public commands

- `install.ps1`: validate the delivery contract and Python, verify the lock
  checksum, create `.venv`, install exact dependencies, initialize runtime, and
  run Doctor;
- `start.ps1`: enforce loopback, verify health, record confirmed process
  identity, and optionally open the browser;
- `stop.ps1`: stop only a confirmed ToYouGen process;
- `doctor.ps1`: inspect environment, schema, storage, FFmpeg, providers, health,
  and redacted recent logs; optionally export a support bundle;
- `backup.ps1` and `restore.ps1`: create and recover verified streaming archives
  without overwriting projects;
- `update.ps1`: verify backup, refuse dirty source, use fast-forward-only update,
  synchronize dependencies, migrate, and re-run Doctor;
- `uninstall.ps1`: remove installed runtime components while preserving user data
  unless a separate explicit destructive confirmation is given;
- `build_release.ps1`: create the deterministic package from a clean tracked
  revision.

## Version and compatibility

- application version: `1.0.0-rc.1`;
- intended tag: `v1.0.0-rc.1`;
- data schema: 1;
- supported data schema: 1;
- platform: Windows 10/11;
- Python: 3.10 or newer.

Migrations are idempotent. Data written by a newer unsupported schema fails
closed. The intended tag is recorded for provenance, but this work does not
create or push a tag.

## Release artifact

```text
dist\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip
dist\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip.sha256
```

The builder refuses dirty tracked source. The ZIP contains tracked release files
and `release-manifest.json` with application version, channel, schema, source
revision, intended tag, platform, Python contract, delivery flags, and SHA-256
for every member. It excludes Git metadata, `.venv`, user data, outputs, exports,
cache, logs, backups, and secrets.

`requirements-lock.txt` pins exact dependency versions, and
`requirements-lock.sha256` detects lock modification before pip runs. Downloaded
wheel hashes are not embedded because this artifact intentionally relies on the
configured package index; a future offline product must ship and verify a
complete reviewed wheelhouse.

## Lifecycle and safety gates

Step 19 exercised installation, start/health/stop, Doctor, backup inspection and
restore, update simulation, schema handling, and uninstall with data retention
on a Windows path containing spaces. Packaging reproducibility and member hashes
received automated coverage. Security contracts reject dirty checkout updates,
foreign PIDs, unsafe runtime roots, traversal, link-like paths, corrupt backups,
and newer schemas.

The release documentation is split into:

- `RELEASE_INSTALLATION.md`;
- `RELEASE_UPDATE.md`;
- `RELEASE_BACKUP.md`;
- `RELEASE_TROUBLESHOOTING.md`;
- `ADR-001-WINDOWS-DELIVERY.md`.

## Support boundary and residual risks

- Fresh installation needs internet and package-index access; offline install is
  unsupported by this artifact.
- FFmpeg/ffprobe and live providers are configured externally.
- Live provider tests require explicit authorization, credentials, and budget;
  they are not part of local release qualification.
- The application is loopback single-user software and must not be exposed as a
  remote service.
- A clean Windows VM qualification remains a separate evidence item. A same-host
  isolated-root rehearsal is not equivalent to a clean-machine pass.
- Publisher signing, a hash-pinned wheelhouse, and embedded-runtime maintenance
  belong to a future offline distribution decision.

## Release status

Step 19 delivered the lifecycle and packaging foundation. Final GO requires the
Phase 7 clean-revision build, archive verification, CI matrix, repository
language gate, isolated installation/backup rehearsal, current full test suite,
browser evidence, and a machine-readable qualification record. No tag, push, or
public release is authorized by this report.
