# Factual and export safety

This document defines the Phase 1 safety contract for final-script analysis and
first-video export. The contract is deliberately fail-closed: a missing,
legacy, stale, mismatched, suspicious, or blocked report never counts as
evidence that an export is safe.

## Fact report version 2

The deterministic fact pipeline performs these stages:

1. Normalize Unicode text without discarding Cyrillic or meaningful numbers.
2. Detect `en`, `ru`, `uk`, `mixed`, or `und` language at script and sentence
   level.
3. Segment sentences and tokens with locale-aware stopwords and lightweight
   stemming.
4. Extract checkable claims and report extraction coverage. Suspiciously low
   coverage is a blocker, not a passing result.
5. Match each claim to exact evidence sentence spans with source and character
   offsets.
6. Calculate anchor, meaningful-token, predicate, and numeric coverage
   separately.
7. Check conflicting numbers, negation, opposing predicates, reversed
   causality, and population-scope changes before assigning a verdict.

Every checkable claim receives exactly one verdict:

- `supported`: the exact local evidence span covers the claim's anchors,
  predicates, and meaningful content without a detected conflict;
- `contradicted`: the best relevant local span contains an explicit conflict;
- `insufficient`: relevant evidence exists or overlaps, but does not justify
  support;
- `not_checkable`: the extracted statement is opinion, creative narration, or
  otherwise unsuitable for deterministic evidence checking.

A shared year, number, or proper name is never sufficient support. Confidence
is an explicit combination of coverage components; it is not a semantic truth
probability. The matcher is intentionally conservative and does not replace
editorial or expert review.

Fact reports use `fact_schema_version: 2` and matcher metadata
`deterministic-multilingual/2`. Version 1 reports remain historical artifacts
but are not export-eligible.

## Locale-aware content quality

Content quality analyzer version `deterministic-content-quality/2` routes
rules through `en`, `ru`, and `uk` packs. Unsupported or unclear language uses
an explicit fallback and remains visible in report metrics.

The report exposes hook, promise, transition, payoff, conclusion, CTA,
placeholder, repetition, terminology-density, narration-duration, and source
coverage signals. A question mark or number alone cannot satisfy the hook
requirement. These rules are transparent heuristics; approval remains a human
decision.

## Export readiness contract

`ExportReadinessContract` schema version 1 has three API statuses:

- `NOT_READY`: at least one hard blocker exists;
- `READY_WITH_WARNINGS`: only overrideable warnings remain;
- `READY`: every required check passed automatically or all current warnings
  were covered by a valid override.

The UI and export manifest additionally identify the quality gate as
`blocked`, `warning_approval_required`, `human_override`, or
`automatically_passed`.

Each blocker is machine-readable and contains exactly these fields:

```json
{
  "code": "CONTENT_REPORT_STALE",
  "stage": "quality",
  "severity": "error",
  "message": "A fresh content-quality report is required.",
  "remediation": "Run content-quality analysis for the approved script.",
  "artifact_kind": "final_script",
  "artifact_id": "final_script",
  "revision_id": "revision-id"
}
```

Export requires all of the following for the exact approved final-script
revision and SHA-256:

- a passing validation report;
- a fact report using schema 2 and the current matcher;
- no suspicious fact extraction, contradiction, or insufficient evidence;
- a current analyzer-v2 content-quality report with no blockers;
- approved and validated audio and visual inputs;
- a completed render with passing media validation;
- no other readiness blocker.

Missing reports, old schemas, stale revisions, hash mismatches, malformed
reports, and failed media validation are hard blockers.

## Human warning override

Only warnings are overrideable. Hard blockers can never be waived. The request
must identify every and only the current warning codes and must be bound to the
approved revision. It records an operator, reason, UTC time, and either a scope
or expiry:

```json
{
  "schema_version": 1,
  "reason": "Reviewed the localized editorial warnings before export.",
  "operator_id": "local-operator",
  "created_at": "2026-08-01T12:00:00Z",
  "blocker_codes": ["CONTENT_QUALITY_WARNINGS"],
  "revision_id": "revision-id",
  "scope": "single_export"
}
```

Unknown fields, duplicate or incomplete blocker lists, non-UTC timestamps,
future creation times, expired overrides, and revision mismatches are rejected.
The accepted override and deterministic override ID are written to the export
manifest. The API returns HTTP 409 with code `EXPORT_NOT_READY` and the full
readiness contract when export cannot proceed.

## Migration and operator procedure

Existing exports remain immutable. Before making a new export from an older
project:

1. Approve the intended final-script revision.
2. Run validation, fact-check, and content-quality analysis again.
3. Resolve every contradiction, insufficient-evidence result, extraction
   blocker, and content-quality blocker.
4. Review any remaining warnings and, if justified, submit an explicit scoped
   override.
5. Recalculate readiness and export.

The first-video script was reanalyzed without changing runtime files. Its
1,030 words and 91 sentences produced five checkable claims, all
`insufficient`, and suspicious extraction coverage. The content report was
blocked. Its legacy fact report used schema 1 and therefore cannot satisfy the
new gate. This is the expected safe outcome: the old positive result is
invalidated until stronger local evidence and a fresh analysis are provided.

No internet verification or paid provider request is performed by this local
deterministic gate.
