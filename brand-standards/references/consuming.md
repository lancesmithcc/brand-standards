# Consuming a brand: the contract (schema 2.x)

Every asset skill (web, print, social, posters, images, video, decks, ads) binds to
one file: `brand-standards.json`. This page is the contract. Field paths below are
**stable for all 2.x schema versions**; renaming or removing one requires schema 3.0.0.
New optional fields may appear in 2.x minors, so ignore keys you do not know.

## 1. Find it, or stop

Resolve in this order and use the first hit:

1. A path the user gave in the request.
2. `$BRAND_STANDARDS` environment variable (path to the JSON).
3. `./brand/brand-standards.json` from the project root (the default; `new-brand.py` creates it).
4. `brand-standards.json` found by `find . -maxdepth 3 -name brand-standards.json -not -path '*/node_modules/*'`.
   More than one: ask the user which brand. Never pick silently.

**None found: stop and say so.** Tell the user to run the `brand-standards` skill.
Do not invent colours, fonts or a logo, and do not fall back to a generic palette.

## 2. Gate on validation

```bash
python3 ~/.claude/skills/brand-standards/scripts/validate.py brand/brand-standards.json --quiet
```

Exit 0: consume. Exit non-zero: stop and report the errors. Warnings (approximate CMYK,
missing font files, channel specs snapshot) do not block, but surface the ones that
touch your medium (for example a print job with `cmyk_source: approximate:*`).

All file paths in the JSON are **relative to the JSON's folder**.

## 3. Read values

Token references look like `{brand.primary}` or `{roles.light.text.body}`. Resolve them,
never copy the raw string into output:

```python
import os, sys
sys.path.insert(0, os.path.expanduser("~/.claude/skills/brand-standards/scripts"))
import brandlib as bl
d = bl.load("brand/brand-standards.json")
ink = bl.color_of(d, d["color"]["roles"]["light"]["text"]["default"])   # -> "#1E1A17"
bl.resolve(d, d["components"]["card"]["border"])                         # -> "1px solid #E2DDD4"
```

Web projects can instead link `brand/tokens.css` (rendered by `render.py`): CSS custom
properties `--color-<palette>`, `--bg-*`, `--text-*`, `--ui-*` (light default, dark via
`prefers-color-scheme` or `[data-theme=dark]`), `--font-display|body|mono`,
`--type-<step>-size|lh|weight|tracking`, `--space-N`, `--radius-*`, `--shadow-*`,
`--ease-*`, `--dur-*`, `--container-*`, plus `@font-face` for local font files.

## 4. Colour: use roles, not palette names

| Need | Path |
|---|---|
| Page / card / dark band / brand block | `color.roles.<mode>.bg.page` · `.surface` · `.inverse` · `.primary` (`.sunken` optional) |
| Headline / body / muted text | `color.roles.<mode>.text.default` · `.body` · `.muted` |
| Text on dark band / on brand block | `text.on-inverse`, `text.muted-on-inverse` · `text.on-primary` |
| Links, accent | `text.link`, `text.link-hover`, `text.accent` (optional) |
| Borders, focus | `color.roles.<mode>.ui.border` · `.border-strong` · `.focus-ring` |
| Print colour | `color.<group>.<name>.cmyk` (+ `.cmyk_source`: `specified` or `approximate:*`), `.pantone` (may be null) |
| Charts | `color.dataviz.categorical[]` (in order, max 6), `.sequential[]`, `.diverging[]`, `.rules[]` |
| Photo overlays | `color.overlay.photo_horizontal`, `.photo_bottom` |

`<mode>` is `light` or `dark`. Pairings that are not in `accessibility.contrast_pairs`
with `aa: true` (or `aa_large: true` for large text and graphics) are off-limits.
The brand-wide floor is `accessibility.min_ratio` (`{"normal": 4.5, "large": 3.0}`, added
in 2.1; default to those values on a 2.0 brand that lacks it).

## 5. Logo: pick the variant by background, never recolour

Variants (always present, possibly `{"not_applicable": reason}`):
`primary`, `reversed`, `mono-dark`, `mono-light`, `icon`, `wordmark`.
Usually also `icon-reversed`, `icon-mono-light`.

| Field | Meaning |
|---|---|
| `logo.variants.<v>.files.svg` | Vector for web, decks, video |
| `logo.variants.<v>.files.png["1x"\|"2x"\|"4x"]` | Raster exports |
| `logo.variants.<v>.files.pdf_cmyk` | Print (ICC-approximate CMYK) |
| `logo.variants.<v>.aspect_ratio` | width / height of the cropped artwork |
| `logo.variants.<v>.clear_space.fraction_of_height` × `x_multiple` | clear space on every side = this × rendered height |
| `logo.variants.<v>.min_size.px_width` / `.mm_width` | never smaller |

**Selection rule** (computed by `contrast.py`, machine-readable):

1. Background is a brand role: read `logo.selection.by_background["<mode>.<bg-role>"]`
   (lockups) or `logo.selection.by_background_icon[...]` (icon contexts: avatars,
   favicons, social watermarks). Value `plate-required` means place on a solid
   `bg.page` or `bg.inverse` plate.
2. Any other background (photo, partner colour): sample the logo footprint's average
   colour, then `python3 scripts/contrast.py brand/brand-standards.json pick --bg '#RRGGBB' [--icon]`.
   It walks `logo.selection.preference` and returns the first variant whose weakest
   fill reaches `min_ratio_colour` (full-colour, reversed; default 4.5) or `min_ratio`
   (one-colour; 3). No pass: use a plate (`logo.selection.photo_rule`).
3. Never apply CSS filters, opacity, outlines or shadows to a logo; never redraw it.
   `logo.misuse[]` lists the rest.

## 6. Type: per-medium scales

`typography.media.<medium>` where `<medium>` is `web` (rem, clamp), `print` (pt),
`social` (px at `canvas_px`, 1080 wide), `video` (px at 1920×1080), `slides` (px at 1920×1080).

Each has `unit`, `min_size` (hard floor), optional `min_body`, and `steps.<name>` with
`size`, `lh`, `weight`, `family` (`display|body|mono`), optional `tracking`, `transform`, `use`.
Resolve `family` through `typography.families.<family>`:
`stack` (web), `files{weight: path}` (print, video, slides need real files), `licence`.
Scale social/video sizes linearly for other canvases (`size × canvas_width / canvas_px[0]`),
but never below `min_size` after scaling.

## 7. Layout and safe zones

| Medium | Path | Key fields |
|---|---|---|
| Web | `layout.web` | `containers`, `breakpoints`, `grid`, `section_padding`, `deploy` |
| Print | `layout.print` | `bleed_mm`, `bleed_in`, `safe_margin_mm`, `color_mode`, `min_resolution_ppi`, `formats.<name>.trim_mm`, optional `icc` (output intent key/description/path; default by `meta.location`) |
| Organic social | `layout.social` | `formats.<name>.canvas_px`, `.safe_px{top,right,bottom,left}`, `logo_placement` |
| Video | `layout.video` | `canvas_px`, `action_safe_pct`, `title_safe_pct`, `lower_third{x_px,y_px,max_width_px,plate}`, `vertical` |
| Slides | `layout.slides` | `canvas_px`, `margin_px`, `columns`, `gutter_px`, `baseline_px` |
| Ads and posts | `layout.channels.<platform>` | see below |

`layout.channels` keys (always present): `google`, `facebook`, `instagram`, `tiktok`,
`x`, `bluesky`, `linkedin`, plus `verified` (snapshot date). Each platform:
`kind`, `placements.<name>{canvas_px, aspect, safe_px?, min_px?, note?}`,
`text_on_image`, `copy_limits{field: max_chars}`, `file_limits{...}`,
`logo_variant` (guidance; still apply the selection rule), `type_scale` (which
`typography.media` scale to use). **Recheck live platform specs before posting**
(references/channels.md); the JSON is a dated snapshot.

## 8. Words, motion, imagery

- `voice.tone`, `.principles`, `.do`, `.dont`, `.banned_words` (reject copy that contains
  one), `.preferred_terms{use: instead_of}`, `.punctuation` (em dashes are banned),
  `.channels.<web|social|email|print|video|signage>{sample, max_words}`.
- `motion.ui{easing, duration}`, `motion.logo_animation{variant, duration_ms, sequence[]}`,
  `motion.lower_thirds{in_ms, hold_ms, out_ms}`, `motion.captions{max_chars_per_line, max_lines}`,
  `motion.transitions{default, allowed[], banned[]}`, `motion.reduced_motion`.
- `imagery.source_priority[]` (ranked: owned photography, GPT Image 2, stock, fal.ai),
  `.approved_subjects`, `.strictly_prohibited`, `.overlay`, `.technical`
  (`max_long_edge`, `weight_budget_kb`), `.checklist` (run per image), `.current_assets`.
- `imagery.provenance_required` (bool, added in 2.1; treat as `true` when absent): every
  generated or stock image needs a credits/provenance record (model + prompt, or author +
  licence + URL) before it ships. The QA gate's rights check enforces it.
- `iconography{style, stroke_px, grid_px, sizes_px, min_px, library, color, rules}`.
- `components.<button|link|card|input|badge|alert|nav|table|...>` values are role refs.

## 9. Pass the QA gate

Run the universal gate on every finished asset before delivery:
`python3 ~/.claude/skills/media-hygiene/scripts/asset_qa.py <assets> --brand <json> --medium <m>`.
Exit 0 only. Waive a check only through a sidecar `<file>.asset.json` `"waive": {"check": "reason"}`
when the content is legitimately exempt (render.py does this for the styleguide's
documented banned-word list); never weaken the brand to pass.

## 10. Report what you used

When you ship an asset, say which brand file and version you used
(`meta.brand`, `meta.version`, `schema_version`) and which logo variant and type scale.
If the brand lacked something you needed (for example no font files for a video
render), say so instead of substituting silently.
