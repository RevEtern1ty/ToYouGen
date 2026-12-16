# Provider Security, Qualification, and Costs

This document defines the provider trust boundary introduced in production
quality Phase 5. It covers text endpoints, provider secrets, qualification
evidence, and local price estimates. It does not authorize a live or paid
request.

## Endpoint privacy boundary

Text generation has four explicit modes:

- `mock` is deterministic and offline;
- `local_http` accepts only `http` or `https` loopback endpoints such as
  `localhost`, `127.0.0.1`, or `::1`;
- `remote_http` accepts only HTTPS endpoints on a non-loopback host and requires
  explicit consent for the canonical endpoint hostname;
- `openai` uses only `https://api.openai.com/v1/responses` and requires consent
  for `api.openai.com`.

The Settings screen previews the canonical hostname before saving consent.
Consent is bound to that hostname, not to a display label or an arbitrary URL.
Changing the endpoint host invalidates the old consent.

Before every local or remote request, ToYouGen resolves the endpoint. A local
endpoint must resolve exclusively to loopback addresses. A remote endpoint must
resolve exclusively to public, globally routable addresses. Provider requests
ignore environment proxies. Every redirect and the final response URL are
validated again against the original privacy scope and consent hostname.
Credentials in URLs and URL fragments are rejected. JSON responses are bounded
and, when a `Content-Type` header is present, must declare JSON.

These checks reduce hostname confusion, DNS rebinding, redirect, proxy, and
server-side request-forgery risks. They cannot protect a machine or logged-in
account that is already compromised.

## Legacy endpoint migration

Older settings may label a non-loopback HTTPS URL as `local_http`. Such a file
is readable only so the Settings screen can explain the problem. Generation,
Doctor readiness, and qualification remain blocked.

To migrate:

1. Open Application Settings or the affected project's Settings screen.
2. Change the provider from `local_http` to `remote_http`.
3. Verify the displayed hostname and the HTTPS endpoint.
4. Check the remote-data consent box and save.

The old file is not silently reclassified and consent is never inferred. If the
endpoint should have been local, replace it with a loopback URL and keep
`local_http` instead.

## Secret storage

Provider code reads secrets through the `SecretStore` port. Browser responses
expose only configured/not-configured metadata. Leaving a secret input blank
keeps the existing value; the Settings screen provides explicit delete controls.
Support data, job payloads, provider metadata, and stored raw responses do not
contain returned secret values, and provider error text is redacted.

On Windows, `PlatformSecretStore` uses Windows DPAPI with current-user scope and
application-specific entropy. The store contains versioned base64 ciphertext,
not the plaintext API key. A legacy plaintext JSON store is migrated atomically
on access: values are protected, the same path is replaced, migration metadata
is recorded, and no plaintext backup is created. Corrupt ciphertext or data
protected for another user fails closed.

On platforms without Windows DPAPI, the portable fallback is deliberately
named `portable_plaintext_consent_required`. It is not encrypted. Creating it
requires explicit risk consent, it is restricted to mode `0600` where supported,
and the UI continues to display a warning. Use it only on a trusted single-user
system. An existing portable store remains readable so its secrets can be
updated or deleted.

DPAPI protects secrets at rest from casual file disclosure. It does not protect
against code running as the same Windows user, an unlocked session, process
memory inspection, or a compromised provider.

## Qualification lifecycle

Qualification state is persisted separately from credentials. The state
lifecycle is:

- `NOT_CONFIGURED`: required endpoint, model, consent, or credential is absent;
- `NOT_TESTED`: the real provider is configured but has no current evidence;
- `STALE`: saved evidence belongs to a different configuration fingerprint;
- `EXPIRED`: evidence is older than its 30-day validity window;
- `FAILED` or `CANCELLED`: the authorized canary did not qualify;
- `QUALIFIED`: current evidence matches the active configuration.

The deterministic `mock` provider is `QUALIFIED` with offline evidence. Manual
TTS is `NOT_APPLICABLE`. A configured real provider is never promoted merely
because its settings were saved.

Live checks never run automatically. The canary service requires all of the
following before its runner is invoked:

- the exact authorization phrase `AUTHORIZE LIVE PROVIDER TEST`;
- a configured provider and any required credential;
- a positive `max_cost_usd` no greater than USD 10;
- no pre-request cancellation signal.

The result stores the configuration fingerprint, tested and expiry timestamps,
authorized cap, reported actual cost, request ID, failure code, and whether a
live call occurred. A result exceeding the authorized cap is rejected. The
current browser UI is read-only for qualification and this build has no default
live runner, so real providers honestly remain `NOT_CONFIGURED` or `NOT_TESTED`
unless an explicitly authorized integration supplies and invokes one.

Offline adapter qualification covers deterministic fake outcomes for HTTP 401,
403, 404, 429, selected 5xx responses, timeout, truncated response, invalid
schema, wrong content type, and cancellation. Recording the matrix never sends
a provider request.

## Versioned pricing provenance

The [pricing catalog](../core/config/provider_pricing.v1.json) records the
currency, unit size, effective date, verification window and source URL for
each rate. The reference rates cover standard text tokens for
[Sol](https://developers.openai.com/api/docs/models/gpt-5.6-sol),
[Terra](https://developers.openai.com/api/docs/models/gpt-5.6-terra) and
[Luna](https://developers.openai.com/api/docs/models/gpt-5.6-luna), plus
[ElevenLabs character usage](https://elevenlabs.io/pricing/api).
Long-context charges, cache writes, tools, negotiated discounts and taxes
can change the bill. Verify the applicable rates before any paid run.

Provider responses persist a structured estimate with the catalog version,
quantities, status, amount, currency, and per-unit provenance. An estimate is
diagnostic and is separate from actual provider usage or billing.

If the provider, model, or required unit is absent, the status is `UNKNOWN`. If
the verification window has passed, it is `EXPIRED`. Both states return no
amount and set `acknowledgement_required`; ToYouGen does not fabricate a price.
Refresh and verify the catalog against the provider's current official source
before relying on a budget.

## Verification and current limitations

Phase 5 automated coverage includes endpoint syntax and runtime address checks,
redirect and proxy behavior, hostname-bound consent, legacy migration, secret
migration/update/delete and leak scans, qualification lifecycle and fault
fixtures, price current/unknown/expired behavior, provider response validation,
and browser/API truth.

No live or paid provider request was made while producing this evidence. Real
OpenAI, ElevenLabs, remote HTTP, and local Ollama qualification therefore was
not claimed. The portable non-Windows store remains an explicitly accepted
plaintext risk, catalog freshness requires maintenance, and the logged-in
Windows user remains inside the DPAPI threat boundary.
