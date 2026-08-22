# Repurpose Rendering

## Authority and dependencies

Backend render output is authoritative. Pillow produces deterministic raster pages and
previews; fpdf2 produces PDFs. Both packages already belong to the locked ToYouGen
runtime, so Step 22 adds no rendering dependency or browser engine.

## Profiles

- A4: 210 x 297 mm, home-print oriented, sRGB.
- US Letter: 8.5 x 11 inches, home-print oriented, sRGB.
- Individual card: recipe-defined inches rendered at 300 DPI.
- Preview: bounded sRGB PNG/JPG, explicitly labelled as a preview.

The studio does not claim CMYK or professional press-ready color management.

## Design system

Tokenized templates define background, surface, primary and muted text, accent,
typography scale, spacing, border treatment, image framing, footer, and page margins.
The initial presets are Museum Archive, Vintage History, Minimal Modern, Dark
Documentary, and Kids Educational. Controls are bounded to prevent invalid geometry.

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

Preview rendering is bounded, cacheable, and rebuildable. It may use reduced resolution.
Final output is revision-bound, full quality, validated, and copied into an immutable
export. Render manifests include input hashes so a preview can never be mistaken for an
approved historical output.

## Fonts

The renderer resolves an installed Unicode font from a documented fallback list and
records its file identity in the render manifest. Missing Unicode font support is an
actionable blocker for non-Latin product content; text is never silently transliterated.
