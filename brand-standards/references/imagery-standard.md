# Strict imagery standard (embed in every brand system)

Encode this in `brand-standards.json` (`imagery` block; `render.py` writes it into the MD and styleguide), adapted to the brand's subject matter. The structure and rigor are fixed; the example subjects change per industry.

> **Principle.** Imagery must look like the brand's own work: real, on-tone, true. Every image passes the appropriateness gate before it ships. When in doubt, leave it out.

## Source precedence (owner rule; same order as ~/.claude/docs/image-sourcing-precedence.md)
1. **Owned photography of the actual business**: real people, premises, products, work. Always first. Identifiable people, private spaces or addresses need a signed release.
2. **GPT Image 2** via `/gpt-image`: brand, hero and text-bearing assets (key art, campaign compositions, posters, mockups, ad concepts). Never presented as a real photo of the business's people, premises, products or results.
3. **Stock**: Pexels (no attribution needed) or Unsplash (call `track-download` per use). Real-world scenes owned photography cannot cover yet; placeholders until the shoot.
4. **fal.ai**: fallback generation when the above are unavailable; abstract textures and background plates.

Record the chosen rank per asset in `imagery.current_assets`. Falling down the list is fine; say why.

## Approved subjects
List 4-6 concrete subjects appropriate to the industry (e.g. for a contractor: finished homes, craftsmanship close-ups, crews at work, before/after pairs, warm materials).

## Strictly prohibited
- Generated images presented as real photos of the business's people, premises, products or results.
- Clichéd stock for the category (the obvious tropes).
- Cold/teal grading, heavy HDR, oversharpening, fake saturation.
- Watermarked, comp, unlicensed, competitor, or unattributed images.
- Clip-art / cartoon / generic vector illustrations.
- Unsafe, hazardous, or embarrassing depictions.
- Empty staged scenes with no warmth or human scale.
- Stretched, skewed, or upscaled low-res images.

## Safety & suitability
- **PPE / correctness:** if work or hazard is shown, depict correct safety gear and practice for that task. Reject unsafe imagery.
- **People:** authentic, not glamour-posed; represent the real community; faces need a signed release.
- **Respect:** show clients/spaces with care; written consent before publishing anything identifiable.

## Style
- Treatment: natural light, true color, brand-tone-aligned white balance (no cold cast if the brand is warm, etc.).
- Mood: honest, grounded, aspirational-but-attainable; lived-in over staged-empty.
- Composition: rule of thirds; generous uncluttered area for text overlay; subject sharp, background calm.
- Harmony: favor frames carrying the brand's palette tones.
- Grade: subtle, natural; no filters/vignettes except the brand overlay.

## Text-over-photo overlay
Define two overlays from the brand ink color and require >=4.5:1 contrast for any text:
- Horizontal (hero): `linear-gradient(90deg, INK/.92, INK/.78 42%, INK/.42 75%, INK/.28)`
- Caption (bottom): `linear-gradient(0deg, INK/.82, INK/.35 55%, transparent)`
Never set light text on an un-overlaid photo.

## Technical
- Format WebP q80-85 (JPEG q82 fallback; PNG only for transparency). sRGB.
- Max long edge: hero 1920 source / serve <=1680 · section 1600 · card 1000 · thumb 600.
- Weight budget: hero <=220KB · section <=180KB · card <=120KB · thumb <=40KB (enforced by `optimize-images.sh` via the manifest budget column; it never upscales).
- `loading="lazy"` below the fold; eager on the LCP hero. Set width/height (or aspect-ratio). `object-fit:cover`.

## Licensing
Record owned consent, GPT Image 2 (log prompt + output path), Pexels (no attribution), Unsplash (track-download required), fal.ai (log model + prompt).

## Alt text
Descriptive + specific (what + setting). Decorative-only: `alt=""`.

## Appropriateness gate (run per image)
1. Owned, or sourced in precedence order and licensed (never scraped)?
2. Not a generated image presented as a real photo of the business?
3. On-tone, true colour, brand tones present?
4. Safety correct / nothing embarrassing if people or work shown?
5. Consent/release on file if identifiable?
6. Text overlay applied, >=4.5:1?
7. Correct ratio, sRGB, WebP, under weight, dimensions set?
8. Descriptive alt text written?

## Asset manifest
List every image used, its slot, and source; flag placeholders to replace with owned photography.
