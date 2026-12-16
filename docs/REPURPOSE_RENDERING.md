# Repurpose Rendering

## Authority and dependencies

Backend render output is authoritative. Pillow produces deterministic raster pages and
previews; fpdf2 produces PDFs. Both packages already belong to the locked ToYouGen
runtime, so Repurpose adds no rendering dependency or browser engine. PDFs retain the
pixel-faithful page image and add an invisible Unicode text layer for search and basic
text extraction.

## Profiles

- A4: 210 x 297 mm, home-print oriented, sRGB.
- US Letter: 8.5 x 11 inches, home-print oriented, sRGB.
- Individual card: recipe-defined inches rendered at 300 DPI.
- Preview: bounded sRGB PNG, explicitly labelled as a print-page preview.

The studio does not claim CMYK or professional press-ready color management.

## Design system

Tokenized templates define background, surface, primary and muted text, accent,
typography scale, density, spacing, border treatment, image framing, footer, page
margins, supported orientation, crop marks, and card columns.
Historical presets remain supported. Design System 2.0 adds Museum Archive,
Documentary, Vintage Editorial, Modern Reference, Academic Clean, and Illustrated
Learning. Controls are bounded to prevent invalid geometry.

Step 24 preview and final rendering consume the same immutable composition document.
The document captures layout family, ordered source IDs, blocks, theme, density,
audience, language, and page geometry. Its hash is recorded in both preview and final
render evidence. Card variants support paired front/back sheets or individual 300-DPI
cards; timeline variants support vertical, horizontal, and museum layouts.

## Safety and validation

Rendering validates page geometry, safe margins, card grid, text fit, image signatures,
pixel dimensions, and effective print DPI. Known incompatible rights block export.
Unknown manually imported rights require a persisted confirmation. Source images are
never labelled high resolution merely because the renderer enlarged them.

The effective DPI formula is:

`effective DPI = source pixels along an axis / printed inches along that axis`

The lower axis result is authoritative. Values below the configured recommendation are
reported with the printed size and source dimensions.

## Preview separation

Preview rendering is bounded, cacheable, page-addressable, and rebuildable. It may use
reduced resolution.
Final output is revision-bound, full quality, validated, and copied into an immutable
export. Render manifests include input hashes so a preview can never be mistaken for an
approved historical output.

## Fonts

The renderer resolves an installed Unicode font from a documented fallback list and
records its file identity in the render manifest. Missing Unicode font support is an
actionable blocker for non-Latin product content; text is never silently transliterated.
