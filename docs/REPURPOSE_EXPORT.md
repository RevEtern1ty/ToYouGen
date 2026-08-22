# Repurpose Export

## Package structure

Each immutable marketplace package has four separated areas:

```text
customer_files/
listing/
previews/
internal/
```

Customer files contain printable PDFs and/or individual PNGs. Listing files contain
plain text plus a structured listing manifest. Preview files are honest digital
previews. Internal files contain product, source-map, validation, provenance, and hash
manifests and are never mixed into the buyer-facing ZIP.

## Immutability

Exports are published through an off-path staging directory and atomic directory swap.
An existing export ID is never overwritten. Every file is hashed after publication and
the manifest binds the exact product revision, recipe version, marketplace profile,
design, renderer, and upstream evidence.

## Naming and path safety

Human titles never become paths. Storage uses validated stable IDs and fixed filenames.
All joins are contained below configured project/output/export roots. ZIP members use
normalized relative POSIX names, reject absolute paths and `..`, and never include
local filesystem paths, logs, secrets, provider payloads, or source documents.

## Bundle exports

Bundles select exact approved product revisions, copy customer-facing files once, and
include a clear contents manifest. A stale member blocks a new bundle export. Previously
published bundles remain unchanged.

## Backup and cleanup

Product source-of-truth is below project output and is included by existing project
backups. Marketplace exports are below the configured export root and are included when
the backup includes exports. Existing storage classification protects both locations;
only preview and staging caches are rebuildable.
