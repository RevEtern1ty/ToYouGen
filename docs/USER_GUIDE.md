# ToYouGen User Guide

## Start and choose a language

Start ToYouGen with the Windows launcher or the documented local server command,
then open the loopback address shown by the launcher. Choose English or Russian
from the language selector. The choice is remembered in this browser.

For normal work, use the product stages from left to right. You do not need to
edit YAML or JSON files, know a project folder, or choose an internal project ID.

## Create a project

Open Projects and choose **Create project**. Enter a clear working title and the
creative defaults you already know. ToYouGen creates a short internal ID. Rename
changes the title, not that ID. Duplicate asks only for the new title and creates
a different ID automatically.

Opening a project takes you to its Overview. Read **Next recommended action** and
choose **Continue**. The seven-stage progress line explains what is ready, in
progress, blocked, outdated, or failed.

## Research

Add text, articles, PDFs, or notes that can support the script. A URL by itself
may not contain usable evidence, so check that the imported source includes the
actual text. Mark trustworthy evidence deliberately. Fact checking can only
compare claims with material that is present.

## Write

Create and review the story plan before generating all narration. The writing
sequence is outline, scenes, scene scripts, and final script. Save drafts while
editing and approve only work you want downstream stages to use.

Simple prompt mode exposes audience, tone, style, factual requirements, and
creative direction. Advanced mode exposes provider templates, variables,
rendered request previews, and prompt history.

## Review

Run editorial validation and fact checking on the current final script. Resolve
blocking issues, then approve the exact revision that should enter production.
If an earlier artifact changes, downstream work may become Outdated and must be
reviewed or regenerated.

## Produce

Configure a narration provider or import audio. Review audio by scene because
timing and pronunciation decisions affect the render. Create a visual plan and
fill the required visual slots. Add and inspect a thumbnail separately.

## Render

Run Doctor if FFmpeg is not ready. Review the render plan and its blockers before
starting. Completed revisions remain in render history and can be previewed in
the application.

## Deliver

The Deliver screen shows the validated `final_video.mp4`, duration, resolution,
size, and creation time. Use the embedded player, open the file or containing
folder, create the export package, or return to Render for another version.
ToYouGen prepares media and metadata; publishing to YouTube remains a deliberate
manual action.

## Settings and privacy

Basic settings cover common creative and provider choices. Advanced settings
contain endpoints, timeouts, secrets, media tools, limits, and storage locations.
Open the information control beside a field for its effect, privacy impact,
restart requirement, and default behavior.

Project data is local by default. Data can leave the computer only when you
configure and use a remote AI or TTS endpoint. Stored API keys use Windows
user-bound protection and are not returned to the browser after saving.

## Recovery and support

Use Backups before risky maintenance. Doctor explains environment, storage,
providers, narration, video tools, and projects in plain language, with technical
details available on demand. Support bundles exclude secrets and project content
by default and can anonymize local paths.

If you are unsure what to do next, open Help or restart the First Video Guide.
