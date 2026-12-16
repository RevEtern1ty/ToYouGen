# Text provider, sources, and content quality

This guide covers the production text path introduced in Step 13. It does not
enable audio, image, or video generation.

## Provider modes

ToYouGen keeps four explicit text modes:

- `mock` is deterministic, offline, and used by normal tests.
- `local_http` calls only a loopback HTTP(S) model endpoint.
- `remote_http` calls an operator-consented public HTTPS hostname.
- `openai` calls only `https://api.openai.com/v1/responses` after consent for
  `api.openai.com`.

Remote requests ignore environment proxies and revalidate DNS addresses,
redirects, and the final URL against the saved privacy scope. See
[Provider Security, Qualification, and Costs](PROVIDER_SECURITY_AND_COSTS.md)
for the complete boundary and legacy migration procedure.

The OpenAI implementation uses the Responses API with separate system and user
messages and a strict JSON Schema for outline, scene-plan, and scene-script
responses. This follows the official [Structured Outputs
guide](https://developers.openai.com/api/docs/guides/structured-outputs).

On 2026-07-31, the official [latest-model
guide](https://developers.openai.com/api/docs/guides/latest-model) resolved the
flagship coding/agentic model to `gpt-5.6-sol`; it is the initial UI suggestion,
not a hidden hard-coded requirement. The model remains editable per project.

Configure the provider in Project Settings:

```yaml
script:
  generation:
    provider: openai
    endpoint: https://api.openai.com/v1/responses
    remote_consent_host: api.openai.com
    model: gpt-5.6-sol
    timeout_sec: 60
    temperature: 0.2
pipeline:
  retry_count: 2
```

Provide the key through `OPENAI_API_KEY` or the redacted **Text API key** field
in Application Settings. Saved values are read through the platform secret
store; on Windows they are protected by current-user DPAPI. The key is never
added to provider metadata, persisted raw responses, job payloads, or API
responses. The endpoint is fixed for this provider so a key cannot be sent to
an arbitrary host.

Each request persists:

- the raw provider response;
- provider and model;
- response ID and `x-request-id` when returned;
- elapsed time and bounded attempt count;
- input, cached-input, output, and total token counts;
- a structured USD estimate and source provenance when the model and units have
  current entries in the versioned price catalog.

The estimate is diagnostic, not billing data. Catalog version `2026-08-01.1`
records effective, verified, and expiry dates from the official [OpenAI model
comparison](https://developers.openai.com/api/docs/models/compare). Unknown or
expired pricing returns no amount and requires acknowledgement. Confirm current
provider pricing before budgeting.

HTTP 408, 409, 429, and selected 5xx responses use bounded retries. `Retry-After`
is honored; otherwise exponential backoff with jitter is used. Authentication,
billing, and quota exhaustion are structured non-retryable errors. This follows
the official [rate-limit guidance](https://developers.openai.com/api/docs/guides/rate-limits).

Normal tests never make a paid call. The live smoke is skipped unless both
variables are explicitly set:

```powershell
$env:TOYOUGEN_OPENAI_SMOKE = "1"
$env:OPENAI_API_KEY = "..."
.\.venv\Scripts\python.exe -m pytest -q tests/test_openai_responses_provider.py -k paid_smoke
```

## Local sources

Open **Sources** inside a project to paste text or import `.txt`, `.md`, or
`.pdf`. PDF extraction is available when the optional `pypdf` dependency is
installed. URLs are metadata only: ToYouGen does not crawl or download them.

Every managed source records:

- stable source ID, title, type, import time, and original filename;
- optional source date, author, URL, and notes;
- operator trust level and enabled state;
- normalized-text SHA-256 checksum and character count.

Identical normalized content is rejected as a duplicate. Disabling a source
preserves it but excludes it from evidence matching. Source content and its
index are published together with rollback protection.

Use `[source:source_id]` in a script when an explicit source reference is
needed. The quality analyzer blocks malformed references, unknown IDs, and IDs
of disabled sources. Model output is never loaded as factual evidence; evidence
comes from operator-provided context and enabled local sources.

## Evidence and quality reports

Fact report schema 2 uses four fail-closed verdicts:

- `supported`: an exact local source span covers the claim's meaningful
  content, predicates, anchors, and numbers without a detected conflict;
- `contradicted`: relevant local evidence contains an explicit conflict;
- `insufficient`: overlap or context exists, but support is incomplete;
- `not_checkable`: opinion, creative narration, or another statement unsuitable
  for deterministic evidence checking.

Each claim records language, exact source sentence and character offsets,
coverage components, confidence, source IDs, and contradiction signals. A year,
number, or proper name alone cannot create support. Suspiciously low extraction
coverage blocks the report. Deterministic matching is deliberately conservative
and is not a substitute for expert review.

Open **Project Settings > Content quality policy** to configure audience, style
preset, pacing, duration tolerance, scene bounds, repetition limits, hook,
transitions, conclusion, CTA, factual density, and prohibited filler. Built-in
style presets are:

- science documentary;
- noir narrative;
- educational explainer;
- custom fallback.

The exact rendered prompt remains revision-recorded. Older configs without a
quality block retain their byte-equivalent legacy prompt profile; configs with
the quality block receive the justified preset and evidence instructions.

Open **Quality** and run **Analyze content** against an approved final-script
revision. The resulting `ContentQualityReport` is bound to the artifact revision
and SHA-256. It reports blockers, warnings, metrics, recommendations, evidence,
and unresolved claims. Editing or approving a different revision makes the
previous report visibly stale. Approval remains an explicit operator action;
the analyzer does not silently rewrite or approve text.

Analyzer version 2 uses explicit English, Russian, and Ukrainian rule packs for
hook, promise, transitions, payoff, conclusion, CTA, placeholders, repetition,
duration, terminology density, and source coverage. A question mark or number
alone does not count as a hook. See
`docs/FACTUAL_AND_EXPORT_SAFETY.md` for report migration, export readiness, and
warning-override rules.
