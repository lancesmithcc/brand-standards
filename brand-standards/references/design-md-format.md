# DESIGN.md export — format reference & method notes

Google (Stitch / google-labs-code) open-sourced **DESIGN.md** (Apache-2.0, alpha):
a single portable file that carries a brand/design system so it survives across
AI design sessions, agents, and tools. We generate it from `brand-standards.json`
via `scripts/export-design-md.py`. The JSON stays our source of truth; DESIGN.md
is the interop artifact.

Spec: https://github.com/google-labs-code/design.md (`docs/spec.md`)

## File shape

```
---
# YAML frontmatter = machine-readable tokens
version: "alpha"
name: <required>
description: <optional>
colors:        { <token>: <Color> }          # at least `primary` required
typography:    { <token>: { fontFamily,fontSize,fontWeight,lineHeight,letterSpacing,... } }
rounded:       { <scale>: <Dimension> }
spacing:       { <scale>: <Dimension|number> }
components:    { <name>: { <token>: <value|"{ref}"> } }
---

## Overview            # markdown body = human/agent rationale, h2 headings, fixed order
## Colors              # primary palette required
## Typography
## Layout
## Elevation & Depth
## Shapes
## Components
## Do's and Don'ts
```

Validation rules that matter:
- Frontmatter delimited by `---` on their own lines.
- Section headings are h2 (`##`), **must appear in the order above**, no duplicates.
- Color values: hex, named, `rgb()/hsl()`, wide-gamut `oklch()/oklab()/lch()/lab()`, `color-mix()`.
- Token references use `{path.to.token}` (e.g. `{colors.primary}`).
- **Unknown sections and unknown-but-valid tokens are preserved** — so our extra
  `## Imagery` section and any custom tokens ride along without breaking validators.

## Our JSON -> DESIGN.md mapping (schema 2.x)

| Our JSON | DESIGN.md |
|---|---|
| `meta.brand` | `name` |
| `meta.tagline` (or `industry`) | `description` |
| every palette entry (`color.brand/neutral/semantic/dataviz.palette`) | flat `colors` map (hex) |
| `typography.media.web.steps.*` + family stack | `typography` composite tokens (clamp() collapsed to its max) |
| `typography.media.slides.steps.*` | `typography` tokens `slides-<step>` (px, 1920x1080 canvas) so deck reviews read them as on-scale |
| `typography.media.print/social/video/slides` | listed in `## Typography` prose |
| `radius` | `rounded` |
| `spacing.scale` | `spacing` |
| `components.*` (nested `button.primary` -> `button-primary`) | `components` |
| colour refs (`{brand.x}`, `{neutral.x}`, `{roles.light.text.body}` when it is a palette colour) | `{colors.<name>}` |
| non-colour refs (`{border.hairline}`, `{elevation.md}`, `{radius.sm}`) | resolved to literal values |
| `layout.web/print/video/social` | `## Layout` prose |
| `imagery` | extra `## Imagery` section (preserved, not in spec) |

The exporter refuses to write when placeholders remain, when `color.brand.primary` is
missing (the spec requires `primary`), or when any reference would dangle.

Run:
```bash
python3 scripts/export-design-md.py brand/brand-standards.json -o brand/DESIGN.md
```

## What DESIGN.md teaches us — adopt into our method

1. **Token references everywhere (DRY).** The spec leans hard on `{colors.primary}`
   refs inside `components`. Our JSON already does this in `functional`/`components`;
   keep doing it and make the styleguide/landing resolve refs rather than re-hardcoding
   hex. One value, one place.

2. **Atmosphere-first Overview.** The spec's Overview is written as a holistic
   "look/feel + who it's for + emotional response" paragraph that primes the agent
   before any token. Our `meta` has the pieces (personality, audience, voice) but
   scattered. **Add a single `meta.atmosphere` scene sentence** to the JSON and lead
   the MD/DESIGN.md Overview with it — better priming for downstream generators.

3. **Portability is the point.** A brand system that only our 4 files understand is
   locked in. Emitting DESIGN.md (and, longer term, W3C DTCG / Tailwind via Google's
   CLI) means other tools consume the same truth. Always export it.

4. **Composite typography tokens** (family+size+weight+lh+tracking bundled per role)
   are cleaner than our split `families` + `scale.steps`. Our export already bundles
   them; consider mirroring this shape in future JSON revisions.

5. **Validate, don't trust.** Google ships a CLI to validate/compare/export DESIGN.md.
   Worth wiring `npx @stitch/design-md validate DESIGN.md` (when available) into our
   verify step so the export is provably conformant.

## What we keep that the spec lacks

The spec is deliberately lean. Our system is stricter and we should NOT drop these:
- **Strict imagery standard** (source priority, consent/PPE, overlay/contrast,
  weight budgets, appropriateness gate) — exported as `## Imagery`.
- **Contrast ratios measured + recorded**, accessibility targets, motion rules,
  logo misuse rules. Keep in JSON/MD; fold the headline rules into Do's and Don'ts.
- **oklch + tinted neutrals discipline** and the absolute design-law bans.
