# Project ID Model

## User-facing rule

Users name projects; they do not create internal IDs. Normal create and duplicate
flows accept a title and let the backend allocate the identifier. Rename changes
only the title, so bookmarks, storage paths, revisions, jobs, renders, and exports
continue to refer to the same project.

## Format and allocation

New identifiers use `prj_` followed by eight lowercase hexadecimal characters,
for example `prj_7ac491e2`. The value is short, opaque, filesystem-safe, and does
not leak the title or user content.

`ProjectIdAllocator` draws four random bytes with the operating-system-backed
`secrets` module. It checks the registry, allocation ledger, and project folder
before reserving a candidate. Allocation is protected by an in-process lock and
bounded collision retry.

The ledger is stored under the managed project-data root at
`.toyougen/project_ids.json`. Issued IDs remain reserved even when a project is
deleted, preventing accidental identity reuse.

## Compatibility

Legacy identifiers that satisfy the established topic validation rules remain
readable and writable. Explicit IDs are accepted by application services for
migration and compatibility, then reserved in the ledger. They are not requested
by the normal browser workflow.

## Invariants

- IDs are unique within a runtime.
- IDs are unchanged by rename.
- Duplicate always receives a new ID.
- Titles may contain localized human text; IDs do not.
- API and filesystem containment validation still applies.
- The ledger is runtime data and is never committed as source.

Regression coverage lives in `tests/test_project_id_model.py` and the UI contract
tests that prohibit an ID field in normal create and duplicate forms.
