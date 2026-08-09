# Step 21 screenshot manifest

The `final` directory contains 16 visually inspected screenshots from the real
in-app browser at 1280x720 (device pixel ratio 1):

1. `01-empty-projects-ru.png` — empty Projects, Russian.
2. `02-empty-projects-en.png` — empty Projects, English.
3. `03-new-project-en.png` — New Project dialog, English.
4. `04-new-project-ru.png` — New Project dialog, Russian.
5. `05-project-overview-ru.png` — clean project Overview and 1/7 workflow.
6. `06-settings-basic-ru.png` — Basic Settings.
7. `07-settings-advanced-ru.png` — Advanced Settings.
8. `08-help-center-ru.png` — Help Center.
9. `09-first-video-guide-ru.png` — First Video Guide.
10. `10-research-empty-ru.png` — Research empty state.
11. `11-write-empty-ru.png` — Write stage.
12. `12a-prompt-simple-ru.png` — Simple Prompt without raw templates.
13. `12-prompt-advanced-ru.png` — Advanced Prompt.
14. `13-history-ru.png` — revision History.
15. `14-render-blocked-ru.png` — blocked Render guidance.
16. `15-deliver-video-ru.png` — Deliver with a playing MP4.

At this viewport the browser audit found no missing-key markers, horizontal
overflow, clipped visible elements, or console warnings/errors. Eleven visible
primary/stage/help controls were at least 44 px high. The native modal dialog had
associated labels and a visible 3 px focus outline.

The browser's `fullPage` option produced a distorted mobile-width composition,
so all final evidence uses ordinary viewport captures. The tool did not expose
viewport resizing; 390x844, 768x1024, 1366x768, 1920x1080, and 2560x1440 remain
manual release checks, as does a complete keyboard-only traversal.

The Deliver screenshot uses an isolated CC0 MP4 fixture solely to verify browser
playback and HTTP Range behavior. It is not represented as a pipeline-produced
ToYouGen video.
