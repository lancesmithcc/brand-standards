# Pipeline reference

Every script lives in `scripts/`, reads/writes the brand JSON in place, and exits
non-zero with a plain message on failure. Python 3.10+, Pillow, `jsonschema`;
`rsvg-convert` (or inkscape) for SVG rendering, `gs` for CMYK PDFs, `cwebp` for imagery,
`potrace` or `vtracer` only when the master logo is a raster. No script calls a paid or
hosted API, and none reads credential stores.

| Step | Command | Writes |
|---|---|---|
| Scaffold | `new-brand.py brand` | `brand/brand-standards.json` (template), schema copy, `logo/ fonts/ assets/img/` |
| Ingest | `extract-colors.py logo.svg` | prints exact SVG fills (or raster clusters, transparency ignored) + role hints |
| Logo kit | `logo-kit.py brand/brand-standards.json --master logo.svg --icon-fill '#hex'` | `logo/{source,svg,png,pdf}/`, `logo.variants.*`, `logo.master` |
| Contrast | `contrast.py brand/brand-standards.json` | rgb/oklch/approx CMYK, `accessibility.*_pairs`, `logo.selection.by_background(_icon)` |
| Validate | `validate.py brand/brand-standards.json` | nothing; exit 0 = consumable |
| Render | `render.py brand/brand-standards.json [--landing]` | `tokens.css`, `styleguide.html`, `brand-standards.md` (`index.html` skeleton) |
| Lint | `lint-html.py brand/*.html` | nothing; exit 1 on a design-law ban |
| Gate | `~/.claude/skills/media-hygiene/scripts/asset_qa.py brand/styleguide.html brand/logo/svg/<name>-primary.svg --brand brand/brand-standards.json --medium web` | `qa/QA.json`, `qa/contact-sheet.png`; exit 0 required |
| Look | `screenshot.py brand/styleguide.html` | `brand/shots/styleguide-1440.png`, `-390.png` |
| Export | `export-design-md.py brand/brand-standards.json -o brand/DESIGN.md` | Google DESIGN.md |
| Imagery | `find-images.sh`, `optimize-images.sh manifest.txt` | `assets/img/*.webp` |

## Logo kit details

- **Master**: SVG with flat fills preferred. Gradients, embedded images, `<text>` and
  filters are refused (outline text first). A PNG/JPG master is traced: `vtracer`
  (colour) if installed, else `potrace` once per colour layer (anti-aliasing shades are
  merged into the dominant colour). Neither installed: exit 2 with install hints.
  Always eyeball a traced master against the original before going on.
- **Split**: `--icon-fill '#254acb'` (master fill hexes of the mark) or `--icon-ids a,b`.
  Without it `icon` and `wordmark` are written as `not_applicable` and a warning prints.
- **Recolour**: rewrites `fill`/`stroke` attributes and style properties per variant
  `fill_map` (master hex -> colour ref). Defaults:
  `reversed`: fills that already reach 3:1 on `bg.inverse` stay; near-black becomes
  `text.on-inverse`; others become `brand.primary-light` (or on-inverse).
  `mono-dark` all `brand.ink`; `mono-light` all `text.on-inverse`.
  Put an explicit `fill_map` on a variant in the JSON to override; logo-kit keeps it.
- **Crop**: each variant's viewBox is cropped to its drawn pixels (rendered at 2000 px).
- **Clear space**: x = height of the wordmark's tallest text line, measured from
  pixels; stored per variant as `fraction_of_height`. Icons use a quarter of icon height.
  Set `clear_space.basis` to start with `manual` to stop logo-kit overwriting your value.
- **Exports**: PNG @1x/2x/4x (lockups 600/1200/2400 px wide, icons 256/512/1024),
  CMYK PDF via Ghostscript DeviceCMYK (ICC approximate: proof before print).
- **Min sizes** default to lockup 120 px / 25 mm, icon 24 px / 6 mm, wordmark 100 px / 20 mm;
  edit in the JSON and logo-kit keeps them.

## Contrast details

- Every `text.*` and `ui.*` role is paired with every `bg.*` role in both modes
  (`accessibility.contrast_pairs`: ratio, aa, aa_large, aaa, required_min, pass).
  `accessibility.required_pairs` decides what must pass; the template ships a sane set.
- Translucent colours (`rgba()`, `#RRGGBBAA`) are composited over the background first.
- Data-viz categorical series vs `bg.page` (3:1 required on light).
- Logo pairs: the weakest fill of each variant vs each background. Thresholds:
  `logo.selection.min_ratio_colour` (default 4.5) for full-colour and reversed
  variants, `min_ratio` (3) for one-colour variants. `logo.selection.overrides`
  (`{"light.primary": "mono-light"}`) are tried first and still must pass.
- CMYK: if a colour has no `cmyk` or it is not marked `cmyk_source: "specified"`,
  an approximation is written (Ghostscript `default_cmyk.icc` via Pillow ImageCms when
  present, else the naive formula) and flagged `approximate:*`. Pantone is never
  invented; it stays `null` until a printer or the client supplies it.

## Validator checks

Schema (Draft 2020-12), `schema_version` major, leftover `{{placeholders}}`, every
`{reference}` resolves without cycles, colour roles parse, no pure `#000`/`#fff`
values, computed contrast is present and **fresh** (recomputed and compared, so
hand-typed or stale numbers fail), required pairs and logo grounds pass, and every
referenced file exists. Warnings: approximate CMYK, families without local font
files, missing licence files, the channel snapshot date.

## Styleguide and the QA gate

`render.py` writes `styleguide.asset.json` beside the styleguide: medium web, source owned,
and two waivers with reasons (`brand-voice`: the page documents `voice.banned_words`;
`stats-sources`: figures are token values and sample copy). Contrast samples follow the
requirement they illustrate: text pairs show `Aa` at normal size (large when the pair only
needs 3:1), `ui.*` pairs show a ring, not text. Every glyph used must exist in the brand fonts
(no `≈`); SVG labels use the brand display face.

## Validator: 2.1 additions

`accessibility.min_ratio {normal, large}` and `imagery.provenance_required` (warn when
absent); every type step must be at or above its medium's `min_size` (web rem converted
with `typography.media.web.base`, the root size in px); required text pairs cannot ask
for less than `min_ratio.large`.

## Versioning

`schema_version` is semver (current 2.1.0; 2.0 brands still validate with warnings). Minor: new optional fields. Major: renamed or removed
paths listed in `consuming.md`. Brand content has its own `meta.version`.
