# Repurpose Export

## Package structure

Each immutable export root has four separated areas:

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

Two downloads are published from that root:

- the customer ZIP contains only `customer_files/`;
- the marketplace package contains `listing/`, `previews/`, and the customer ZIP.

Step 24 adds a Buyer Experience manifest and a listing mockup manifest. Both are derived
from actual staged customer files and rendered pages rather than declared estimates.
The marketplace adapter validates the final upload unit against its versioned local
file-count and file-size limits. This is an offline packaging check, not live Etsy state.

HTTP downloads use a recipe-based portable name such as
`Quiz_and_Answer_Key_Customer_Files.zip`. The fixed internal archive names remain an
implementation detail. Range requests are supported for resumable local downloads.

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
include a clear contents manifest. Member directories use recipe names rather than
user-entered titles, so non-Latin titles cannot collapse into ambiguous paths. A stale
member blocks a new bundle export. Previously published bundles remain unchanged.

Product variants include their immutable effective-design snapshot in `internal/`.
Bundle mockups use actual member previews. Exact member revision and export IDs are
recorded in the bundle manifest.

## Backup and cleanup

Product source-of-truth is below project output and is included by existing project
backups. Marketplace exports are below the configured export root and are included when
the backup includes exports. Existing storage classification protects both locations;
only preview and staging caches are rebuildable.
