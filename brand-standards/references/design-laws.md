# Design laws (apply to every brand system)

Commit to choices. Vary across brands. Avoid category-reflex defaults.

## Color
- Use **OKLCH**. Reduce chroma as lightness nears 0 or 100.
- Never `#000` or `#fff`. Tint every neutral toward the brand hue (chroma 0.005-0.01).
- Pick a **strategy** before colors:
  - **Restrained** — tinted neutrals + one accent <=10% (product default).
  - **Committed** — one color carries 30-60% of the surface (identity brands).
  - **Full palette** — 3-4 named roles, each deliberate (campaigns, data viz).
  - **Drenched** — the surface IS the color (heroes, campaign pages).

## Theme
Light vs dark is never a default. Write one concrete scene sentence (who, where, ambient light, mood). If it doesn't force the answer, add detail. Run the sentence, not the category.

## Typography
- Display face should echo the logo's lettering character; pair with a clean body face.
- Hierarchy via scale + weight contrast (>=1.25 ratio between steps).
- Body line length 65-75ch.

## Layout & spacing
- 8-point grid. Vary spacing for rhythm; uniform padding is monotony.
- Cards are the lazy answer; nested cards are always wrong.
- Don't wrap everything in a container.

## Motion
- Ease out with exponential curves. No bounce/elastic.
- Don't animate layout properties (transform/opacity only). Honor `prefers-reduced-motion`.

## Absolute bans (match and refuse; `scripts/lint-html.py` checks the starred ones)
- **Side-stripe borders** (colored `border-left/right` >1px on cards/alerts). *
- **Gradient text** (`background-clip:text` + gradient). *
- **Glassmorphism** (`backdrop-filter`, translucent blurred nav). *
- **Recolouring a logo with CSS** (`filter`, opacity tricks): use the variant file. *
- **Pure black/white** (`#000`, `#fff`, `black`, `white`) as values. *
- **Two primary CTAs above the fold.** One primary per view; others secondary or text links. *
- **Identical card grids** (same icon+heading+text repeated 3+ times). *
- **Em dashes or ` -- `** in copy. *
- **The hero-metric template** (big number + label + gradient).
- **Modal as first thought.**
- **Two same-tone sections adjacent**: alternate light and dark bands.

## Copy
- Every word earns its place. No restated headings.
- **No em dashes** and no `--`. Use commas, colons, semicolons, periods, parentheses.

## The AI-slop test
If someone could say "AI made that" without doubt, it failed. If the theme + palette are guessable from the category name alone (finance->navy+gold, crypto->neon-on-black), rework until they are not.
