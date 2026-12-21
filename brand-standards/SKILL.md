---
name: brand-standards
description: Build and maintain the single machine-readable brand source of truth (brand/brand-standards.json, schema 2.x) from a logo plus a short brief, and define how every other asset skill consumes it. Produces a validated token JSON (colour roles for light/dark, CMYK, data-viz, per-medium type for web/print/social/video/slides, print bleed and safe zones, social/video/slide safe areas, ad-channel specs for Google, Facebook, Instagram, TikTok, X, Bluesky, LinkedIn), a full logo kit (primary, reversed, mono-light, mono-dark, icon, wordmark as SVG, PNG 1x/2x/4x, CMYK PDF) with a computed background-to-variant rule, computed WCAG contrast, voice, motion, imagery and components, plus tokens.css, styleguide.html, brand-standards.md and DESIGN.md. Use for "brand standards", "brand guidelines", "brand book", "style guide", "design tokens from a logo", "logo kit", or whenever another skill needs brand values and must read them from brand-standards.json.
---

# Brand standards

One JSON is the brand. Everything else (styleguide, MD, tokens.css, DESIGN.md, every
poster, post, deck, video and page made by other skills) is derived from it.
Scripts compute what can be computed (contrast, CMYK approximations, logo variants,
variant-per-background); you author judgement (palette, type, voice, imagery rules).

Paths below: `S=~/.claude/skills/brand-standards/scripts`, brand folder `brand/` in the project.

## Workflow

1. **Ingest.** Look at the logo image yourself. Then `python3 $S/extract-colors.py logo.svg`
   for exact fills (SVG) or clustered ink colours (raster; transparency ignored).
   Raster-only logo: logo-kit traces it (vtracer or potrace); check the trace by eye.
2. **Brief.** Need: brand name, what they do, where, primary audience (specific),
   3-6 personality words, register (brand or product), channels they will use. Ask 2-3
   focused questions if missing. Never synthesise a brief from the logo alone.
3. **Tokens.** `python3 $S/new-brand.py brand` then fill every `{{...}}` in
   `brand/brand-standards.json`, applying `references/design-laws.md`:
   colour strategy, neutrals tinted to `color.strategy.neutral_hue`, roles for light
   AND dark, data-viz palette, type families with local font files + licence, per-medium
   type scales, voice with banned words and per-channel samples, motion, imagery with the
   source precedence (owned photography, GPT Image 2, stock, fal.ai). Keep the
   `layout.channels` block; recheck values you change against `references/channels.md`.
   Copy font files into `brand/fonts/` when they are installed locally or supplied.
4. **Logo kit.** `python3 $S/logo-kit.py brand/brand-standards.json --master logo.svg --icon-fill '#hex-of-mark'`
   Writes all variants by rewriting fills (never CSS filters), crops, PNG 1x/2x/4x,
   CMYK PDF, measured clear space, min sizes, and registers paths in the JSON.
5. **Contrast.** `python3 $S/contrast.py brand/brand-standards.json`
   Writes rgb/oklch/approximate CMYK, every role-pair ratio, data-viz and logo pairs,
   and `logo.selection.by_background(_icon)`. Fix any FAIL by changing tokens, then rerun.
6. **Validate.** `python3 $S/validate.py brand/brand-standards.json` must PASS (schema,
   references, no placeholders, no pure #000/#fff, fresh computed contrast, files exist).
7. **Render.** `python3 $S/render.py brand/brand-standards.json` writes `tokens.css`,
   `styleguide.html`, `brand-standards.md`. Then `python3 $S/lint-html.py brand/styleguide.html`.
8. **Look.** `python3 $S/screenshot.py brand/styleguide.html` (1440 and 390 wide).
   Open both PNGs and read them: logo on the right grounds, nothing clipped, no
   horizontal overflow on mobile, type specimens legible, tables readable. Fix and repeat.
9. **Gate.** `python3 ~/.claude/skills/media-hygiene/scripts/asset_qa.py brand/styleguide.html brand/logo/svg/<name>-primary.svg --brand brand/brand-standards.json --medium web`
   must exit 0; open `qa/contact-sheet.png`. Fix the renderer/template, not just the output.
10. **Independent critique.** Hand the screenshots and JSON to a fresh reviewer (the
   `critique` skill or a subagent with no build context) against design-laws.md and
   consuming.md. Apply material fixes; rerun 5-9.
11. **Export.** `python3 $S/export-design-md.py brand/brand-standards.json -o brand/DESIGN.md`
    (refuses on placeholders, missing primary, or dangling refs).

Optional landing page: `render.py --landing` writes an `index.html` skeleton with tokens
and logo files injected; write the copy, source images in precedence order
(`find-images.sh` for stock, `optimize-images.sh` enforces size and weight budgets and
never upscales), then lint and screenshot it.

## Consuming this brand (contract for every other skill)

Full contract with every stable field path: `references/consuming.md`. In short:

1. **Find** the JSON: path from the user, else `$BRAND_STANDARDS`, else
   `./brand/brand-standards.json`, else a `brand-standards.json` within 3 levels
   (several: ask). **None: stop and tell the user to run brand-standards. Never invent
   colours, fonts or logos.**
2. **Gate:** `python3 $S/validate.py <json> --quiet` must exit 0. Paths in the JSON are
   relative to its folder. Resolve `{refs}` with `brandlib.resolve` (or use `tokens.css` on web).
3. **Read per medium:**

| Medium | Colour | Type | Layout | Logo |
|---|---|---|---|---|
| Web | `color.roles.<light\|dark>.*` or `tokens.css` | `typography.media.web` | `layout.web` | `by_background["light.page"]` etc., SVG |
| Print | palette `.cmyk` (+`cmyk_source`), `.pantone` | `typography.media.print` (pt) + `families.*.files` | `layout.print` (bleed, safe, trim, optional `icc`: GRACoL2013/FOGRA39/FOGRA51..., default by `meta.location`) | variant `files.pdf_cmyk` |
| Social posts | roles | `typography.media.social` (px at 1080) | `layout.social`, `layout.channels.<platform>` | `by_background_icon` / `pick --icon` |
| Ads | roles | scale named by `channels.<p>.type_scale` | `layout.channels.<p>.placements`, `copy_limits`, `file_limits` | `pick --bg` on the real ground |
| Video | roles (dark) | `typography.media.video` | `layout.video` (action/title safe, lower third) | `motion.logo_animation.variant` |
| Slides | roles | `typography.media.slides` | `layout.slides` | `by_background[...]` |
| Imagery | `color.overlay.*` | n/a | `imagery.ratios`, `.technical` | n/a; follow `imagery.source_priority` |

4. **Logo rule:** brand-role ground: `logo.selection.by_background["<mode>.<bg-role>"]`
   (icons: `by_background_icon`). Any other ground (photo, partner colour): sample the
   footprint and run `python3 $S/contrast.py <json> pick --bg '#RRGGBB' [--icon]`.
   `plate-required` or no pass: solid page/ink plate. Keep `clear_space.fraction_of_height`
   × height clear, never below `min_size`, never filter, recolour or redraw.
5. **Words:** reject copy containing `voice.banned_words`; respect channel `max_words`
   and `layout.channels.<p>.copy_limits`; no em dashes.
6. **Report** brand name, `meta.version`, variant and type scale used, and anything missing.

## Files

| Path | What |
|---|---|
| `references/brand-standards.schema.json` | Versioned JSON Schema (2.x); copied next to each brand JSON |
| `references/consuming.md` | The consumer contract, stable field paths |
| `references/pipeline.md` | Script details: logo kit, contrast rules, validator, versioning |
| `references/channels.md` | Ad/post platform specs snapshot and how to use it |
| `references/design-laws.md` | Colour, type, layout laws and the banned patterns lint-html enforces |
| `references/imagery-standard.md` | Strict imagery standard and source precedence |
| `references/design-md-format.md` | DESIGN.md export mapping |
| `templates/` | JSON template, styleguide and landing templates, MD wrapper |
| `scripts/` | new-brand, extract-colors, logo-kit, contrast, validate, render, lint-html, screenshot, export-design-md, find-images, optimize-images, brandlib |

## Rules

- The JSON is canonical. Never hand-edit computed fields (`accessibility.*_pairs`,
  `logo.selection.by_background*`, `cmyk_source: approximate:*`); rerun contrast.py.
- Never invent Pantone numbers. CMYK stays flagged approximate until a printer proofs it.
- No paid or hosted API calls in this pipeline; never read credential stores. Stock
  search keys come only from the environment or the project's own `.env`.
- Requirements: python3 + Pillow + jsonschema; rsvg-convert (or inkscape); gs; cwebp;
  potrace or vtracer for raster masters; Google Chrome (or Node playwright) for screenshots.
