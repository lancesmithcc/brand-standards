# brand-standards (Claude skill)

Logo + short brief -> one validated, machine-readable brand file that every other
asset skill binds to: `brand/brand-standards.json` (schema 2.x).

Generated around it:

- `logo/` full kit: primary, reversed, mono-light, mono-dark, icon, wordmark (+ icon-reversed,
  icon-mono-light) as SVG, PNG @1x/2x/4x and CMYK PDF, with measured clear space, min sizes
  and a computed background-to-variant rule
- `tokens.css` CSS custom properties (light + dark roles, type, space, motion, @font-face)
- `styleguide.html` visual guide: logo kit on its grounds, computed contrast table,
  per-medium type specimens, safe-zone diagrams, channel specs, components, voice, motion, imagery
- `brand-standards.md` human reference, rendered from the JSON
- `DESIGN.md` Google DESIGN.md export

## Quick start

```bash
S=~/.claude/skills/brand-standards/scripts
python3 $S/new-brand.py brand                      # scaffold from the template
python3 $S/extract-colors.py logo.svg              # exact logo colours
# fill brand/brand-standards.json
python3 $S/logo-kit.py brand/brand-standards.json --master logo.svg --icon-fill '#254acb'
python3 $S/contrast.py brand/brand-standards.json
python3 $S/validate.py brand/brand-standards.json
python3 $S/render.py brand/brand-standards.json
python3 $S/lint-html.py brand/styleguide.html
python3 $S/screenshot.py brand/styleguide.html
python3 $S/export-design-md.py brand/brand-standards.json -o brand/DESIGN.md
```

Consumers: read `references/consuming.md`. The short version: find
`./brand/brand-standards.json`, run `validate.py`, read the medium's fields, pick the
logo with `logo.selection.by_background` or `contrast.py pick --bg`, and stop rather
than invent anything if the file is missing.

## Scripts

| Script | Purpose |
|---|---|
| `new-brand.py` | Scaffold `brand/` with the template JSON and a schema copy |
| `extract-colors.py` | Exact SVG fills, or raster ink clusters (transparent pixels ignored) |
| `logo-kit.py` | Variants by recolouring fills, crop, PNG 1x/2x/4x, CMYK PDF, clear space, register in JSON; traces PNG masters with vtracer/potrace |
| `contrast.py` | WCAG ratios for all role pairs, data-viz and logo pairs; variant per background; approximate CMYK; `pick --bg` |
| `validate.py` | Schema + references + placeholders + pure black/white + fresh contrast + files |
| `render.py` | tokens.css, styleguide.html, brand-standards.md, optional landing skeleton |
| `lint-html.py` | Design-law bans: glass, logo filters, gradient text, pure colours, side stripes, two primaries, em dashes, identical card grids |
| `screenshot.py` | Full-page PNGs at 1440 and 390 (Chrome headless or Node playwright) |
| `export-design-md.py` | DESIGN.md; refuses unfilled or primary-less brands |
| `find-images.sh` / `optimize-images.sh` | Stock search (env or project .env key only); WebP with budgets, no upscaling, per-row failure reporting |

## Requirements

python3 with Pillow and jsonschema; `rsvg-convert` (librsvg) or inkscape; Ghostscript;
`cwebp`; `potrace` or `vtracer` for raster masters; Google Chrome for screenshots.
