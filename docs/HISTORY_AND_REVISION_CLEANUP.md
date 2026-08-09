# History and Revision Cleanup

## Revision presentation

History presents revision number, created time, origin, and a human status such
as Current, Approved, Previous, or Unused. Long technical IDs are available in
details, not used as the primary label. Compare and Restore remain the standard
recovery operations.

## Dependency states

Every candidate is classified before deletion:

- `SAFE_TO_DELETE`: no known dependency protects the revision.
- `IN_USE`: an active or downstream artifact references it.
- `PROTECTED`: current, approved, exported, rendered, or audit-required.
- `UNKNOWN`: safety cannot be proven.

Only `SAFE_TO_DELETE` can be permanently removed. In-use and protected history
may be hidden from the normal list while remaining available for reproducibility.

Dependency analysis covers active artifacts, approvals, drafts, stale pointers,
quality reports, audio, visuals, renders, exports, and audit records. Unknown is
fail-closed: inability to prove safety prevents deletion.

## Delete one revision

The browser requests current dependency analysis. If the result is safe, it
requires confirmation and the backend rechecks state before deletion. The server
does not trust a classification supplied by the frontend.

## Clean unused history

1. Request a cleanup preview.
2. Review found, protected, unused, and estimated reclaimed bytes.
3. Confirm the exact preview fingerprint.
4. The backend recomputes dependencies.
5. If state changed, the operation stops and requires a new preview.
6. Eligible revision directories are moved through an atomic cleanup workflow.
7. An audit record preserves the result.

This keeps export and render reproduction intact. Cleanup never deletes a current
or approved revision and never follows a client-provided filesystem path.

Regression coverage lives in `tests/test_safe_history_cleanup.py` and the browser
workflow contract tests.
