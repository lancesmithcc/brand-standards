#!/usr/bin/env python3
"""Extract a logo's real palette and suggest token roles.

  python3 extract-colors.py logo.svg|png|jpg|gif|webp [--top 8]

SVG: reads fill/stroke colours straight from the markup (exact values), and also
     reports their share by rasterising with rsvg-convert when available.
Raster: ignores transparent pixels (alpha < 128) instead of counting them as ink,
     ignores near-white background, merges near-identical colours.
Prints hex / rgb / oklch / share and a suggested role map. Pillow required for rasters.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402


def svg_declared(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    found = re.findall(r'(?:fill|stroke|stop-color)\s*[:=]\s*["\']?\s*(#[0-9a-fA-F]{3,6}\b|rgb\([^)]*\))', src)
    out = []
    for c in found:
        if re.fullmatch(r"#[0-9a-fA-F]{3}", c):
            c = "#" + "".join(ch * 2 for ch in c[1:])
        try:
            rgb = bl.parse_color(c)[:3]
        except ValueError:
            continue
        h = bl.to_hex(rgb)
        if h not in out:
            out.append(h)
    if re.search(r"<(path|rect|circle|polygon|ellipse)\b(?![^>]*fill)", src) and "#000000" not in out and "fill" not in src:
        out.append("#000000")  # default fill
    return out


def raster_counts(path):
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Pillow not installed: pip install Pillow")
    im = Image.open(path).convert("RGBA")
    im.thumbnail((400, 400))
    counts = Counter()
    for r, g, b, a in im.getdata():
        if a < 128:            # transparent: background, not ink
            continue
        if r > 247 and g > 247 and b > 247:   # paper-white background
            continue
        counts[(r, g, b)] += 1
    return counts, im.size


def merge(counts, top):
    merged = []
    for c, n in counts.most_common(200):
        for i, (mc, mn) in enumerate(merged):
            if sum((a - b) ** 2 for a, b in zip(c, mc)) < 700:
                merged[i] = (mc, mn + n)
                break
        else:
            merged.append((c, n))
    merged.sort(key=lambda x: -x[1])
    return merged[:top]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logo")
    ap.add_argument("--top", type=int, default=8)
    a = ap.parse_args()
    if not os.path.isfile(a.logo):
        sys.exit(f"not found: {a.logo}")
    ext = os.path.splitext(a.logo)[1].lower()
    declared = []
    if ext == ".svg":
        declared = svg_declared(a.logo)
        print(f"\nSVG declared colours: {', '.join(declared) or 'none found'}")
        if not shutil.which("rsvg-convert"):
            print("(rsvg-convert not found: shares unavailable; brew install librsvg)")
            rows = [(h, bl.parse_color(h)[:3], None) for h in declared]
            size = None
        else:
            with tempfile.TemporaryDirectory() as td:
                png = os.path.join(td, "l.png")
                subprocess.run(["rsvg-convert", "-w", "600", "-o", png, a.logo], check=True)
                counts, size = raster_counts(png)
            total = sum(counts.values()) or 1
            # snap raster clusters to the exact declared colours
            shares = Counter()
            for c, n in counts.items():
                if declared:
                    best = min(declared, key=lambda h: sum((x - y) ** 2 for x, y in zip(bl.parse_color(h)[:3], c)))
                    shares[best] += n
            rows = [(h, bl.parse_color(h)[:3], 100 * shares[h] / total) for h in declared]
            rows.sort(key=lambda r: -(r[2] or 0))
    else:
        counts, size = raster_counts(a.logo)
        total = sum(counts.values()) or 1
        rows = [(bl.to_hex(c), c, 100 * n / total) for c, n in merge(counts, a.top)]
        if not rows:
            sys.exit("no opaque, non-white pixels found")

    print(f"\nLogo: {a.logo}" + (f"  ({size[0]}x{size[1]} sampled)" if size else "") + "\n")
    print(f"{'HEX':9} {'RGB':16} {'OKLCH':24} SHARE (of ink)")
    for h, rgb, share in rows:
        L, C, H = bl.oklch(rgb)
        print(f"{h:9} {str(tuple(rgb)):16} {f'{L}% {C} {H}':24} {'' if share is None else f'{share:5.1f}%'}")
    if rows:
        ok = [(h, bl.oklch(rgb)) for h, rgb, _ in rows]
        darkest = min(ok, key=lambda x: x[1][0])
        most_sat = max(ok, key=lambda x: x[1][1])
        lightest = max(ok, key=lambda x: x[1][0])
        print("\nSuggested roles (confirm by eye):")
        print(f"  primary  -> {most_sat[0]}  (most saturated)")
        print(f"  ink      -> {darkest[0]}  (darkest)")
        if lightest[0] not in (darkest[0], most_sat[0]):
            print(f"  tint     -> {lightest[0]}  (lightest)")
        print(f"\n  Tint neutrals toward hue ~{darkest[1][2] if darkest[1][1] > 0.004 else most_sat[1][2]} "
              "(chroma 0.005-0.02). Never pure #000/#fff.")
        if ext == ".svg":
            print(f"  logo-kit: --icon-fill '{most_sat[0].lower()}' if the mark is drawn in that colour.")
    print()


if __name__ == "__main__":
    main()
