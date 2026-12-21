# Channel specs (ads and posts)

Source for the `layout.channels` block. The **field names are stable** (schema 2.x);
the **values are a dated snapshot** and platforms change them often. Before any
post or ad goes out, recheck the platform's current spec page and update the JSON
(`layout.channels.verified` holds the snapshot date). Never treat these numbers as
authoritative on the day of posting.

Snapshot: mid-2026, from each platform's published ad/creative specs as known then.

## Field shape (per platform)

```json
"tiktok": {
  "kind": "paid+organic",
  "placements": { "in-feed": { "canvas_px": [1080, 1920], "aspect": "9:16",
                               "safe_px": { "top": 150, "right": 140, "bottom": 440, "left": 60 } } },
  "text_on_image": "...", "copy_limits": { "ad_text": 100 }, "file_limits": { ... },
  "logo_variant": "icon, top-left inside safe zone", "type_scale": "video"
}
```

- `safe_px`: insets (px on that canvas) where platform UI covers the creative:
  captions, buttons, profile, action rails. Keep text and logos inside.
  Absent means the asset is cropped/composed by the platform (Google image assets).
- `copy_limits`: maximum characters per field (some are "visible before truncation").
- `type_scale`: which `typography.media.<scale>` to use; scale linearly to the canvas
  width and respect that scale's `min_size`.
- `logo_variant`: guidance only. The actual variant still comes from
  `logo.selection.by_background(_icon)` or `contrast.py pick`.

## Snapshot table

| Platform | Placements (px) | Safe zone notes | Copy limits (chars) | File limits |
|---|---|---|---|---|
| Google (PMax, Display, Demand Gen, YouTube) | 1200×628 (1.91:1), 1200×1200, 960×1200 (4:5); logo 1200×1200 and 1200×300; YouTube 1920×1080, Shorts 1080×1920 | Image assets are auto-cropped and combined: no overlaid text, buttons or logos. Shorts: right rail and bottom caption area | Headline 30 · long headline 90 · description 90 (one 60) · business name 25 | JPG/PNG, 5120 KB; video via YouTube |
| Facebook | 1080×1080, 1080×1350, 1080×1920 (Stories/Reels), 1200×628 link | Reels/Stories: keep ~14% top and ~35% bottom clear, plus right rail | Primary text 125 visible · headline 40 · description 30 | Image 30 MB JPG/PNG; video MP4/MOV up to 4 GB |
| Instagram | 1080×1080, 1080×1350, 1080×1920; profile grid shows a 3:4 crop | Same Reels/Stories bands as Facebook | Caption 2200 (125 visible) · 30 hashtags | As Facebook |
| TikTok | 1080×1920 in-feed | Right action rail ~140 px, bottom caption ~440 px, top ~150 px | Ad text 100 · display name 20 | MP4/MOV, 500 MB, 5-60 s (9-15 s recommended) |
| X | 1200×675, 1200×1200, website card 800×418 | Previews crop; keep text central | Post 280 · card headline 70 | Image 5 MB, GIF 15 MB, video 1 GB / 140 s |
| Bluesky | 1080×1080, 1200×675, link card 1200×630 | No ad product; organic only | Post 300 · alt text 2000 · 4 images | Image ~1 MB, video MP4 100 MB / 3 min |
| LinkedIn | 1200×627, 1200×1200, 720×900 | Business register: at most one short line on image | Intro 600 (150 visible) · headline 200 (70 recommended) · description 300 | Image 5 MB JPG/PNG/GIF; video MP4 up to 200 MB |

## Rules for consuming skills

1. Read `layout.channels.<platform>` for the placement, then compose inside `safe_px`.
2. Pick the type scale named in `type_scale`; scale to canvas width; never under `min_size`.
3. Check every copy field against `copy_limits` and `voice.banned_words` before export.
4. Export within `file_limits`; for images also respect `imagery.technical.weight_budget_kb`
   where it is stricter.
5. If you could not recheck the live spec, say so in your report.
