# Step 21 UX Handoff

## Scope

Step 21 transforms the production-capable local application into a bilingual,
guided desktop product without replacing its safety-critical backend. The work is
based on `39f8e2d` and lives on
`Development-step-21-ux-localization-guided-workflow`.

## Delivered

- English and Russian interface catalogs with persistent language selection.
- Automatic opaque project IDs and title-only duplication.
- Project Overview and seven-stage guided navigation.
- Human-readable status language and educational empty states.
- Simple and Advanced prompt and settings modes.
- Central field-help registry covering provider, media, privacy, and storage.
- Bilingual Help Center and resumable First Video Guide.
- Dependency-aware revision deletion and cleanup preview.
- Clear Doctor cards, FFmpeg detection actions, and active-instance handling.
- Privacy explanations, safe known-root folder actions, and redacted support
  bundle defaults.
- Embedded latest-video and render-history playback with HTTP range support.
- Fully localized production, render, jobs, recovery, backup, and operator flows.
- Windows workspace path caching that keeps the 100-scene performance budget.

## Verification

The final Python suite on 2026-08-09 completed with 765 passed and 5 skipped in
54.67 seconds. JavaScript syntax, Python compilation, localization parity, static
translation-key resolution, repository language policy, project compatibility,
history cleanup, support-bundle redaction, media range responses, render history,
and performance contracts passed.

The application health endpoint returned HTTP 200 from an isolated runtime. The
execution environment then denied browser inspection of the loopback URL through
its URL security policy. No alternate browser-control mechanism was used. A
manual responsive and screenshot pass therefore remains a release sign-off item;
the code and automated contracts must not be described as visual screenshot
evidence.

## Manual release sign-off

Run the application with an isolated or disposable runtime and inspect both
locales at 390x844, 768x1024, 1280x720, 1366x768, 1920x1080, and 2560x1440.
Cover empty Projects, New Project, Overview, Basic and Advanced Settings, Help,
First Video Guide, Research, Write, Prompt Advanced, History, blocked Render,
and Deliver with a final video. Check overflow, clipping, 44 pixel controls,
keyboard focus, ARIA names, console warnings, and missing translation markers.

## Operational notes

- No paid provider request is required for Step 21 verification.
- Runtime directories and generated projects must remain untracked.
- Do not expose the loopback server to a network interface.
- Publishing remains manual.
- Push, merge, and tag are intentionally outside this handoff.

## Recommended next step

Complete the manual visual sign-off on a host that permits loopback browser
control, attach the viewport screenshots to the Step 21 audit, then review and
merge through the normal repository process.
