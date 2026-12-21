#!/usr/bin/env python3
"""Validate a brand-standards.json. Exit 0 = safe for other skills to consume.

  python3 validate.py brand/brand-standards.json [--no-files] [--quiet]

Checks (errors fail the run, warnings do not):
  1. JSON Schema (Draft 2020-12) from $schema, else the bundled
     references/brand-standards.schema.json. Needs `jsonschema` (pip install jsonschema).
  2. schema_version major matches this skill (2.x).
  3. No template placeholders ({{...}}) left anywhere.
  4. Every {token.reference} resolves (no dangling refs, no cycles), and every
     colour role resolves to a parseable colour.
  5. No pure #000/#fff (or #000000/#ffffff) values anywhere.
  6. Computed data present and fresh: accessibility.contrast_pairs / logo_pairs and
     logo.selection.by_background match a fresh contrast.py run (catches hand-typed
     or stale ratios); every required pair passes.
  7. Every file the JSON references (logo SVG/PNG/PDF, fonts, licence) exists
     relative to the JSON (skip with --no-files).
  8. Warnings: CMYK approximated, font families without local files, no licence file.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402

PURE = re.compile(r"(?<![0-9A-Fa-f])#(?:000|fff|000000|ffffff)(?![0-9A-Fa-f])", re.I)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path")
    ap.add_argument("--no-files", action="store_true", help="skip file-existence checks")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    errors, warns = [], []
    jpath = os.path.abspath(a.json_path)
    jdir = os.path.dirname(jpath)

    try:
        data = bl.load(jpath)
    except FileNotFoundError:
        print(f"FAIL: {a.json_path} not found. Brand consumers must stop here; do not invent a brand.")
        return 2
    except json.JSONDecodeError as e:
        print(f"FAIL: invalid JSON: {e}")
        return 2

    # 1 schema
    schema_path, note = bl.find_schema(jpath, data)
    if note:
        warns.append(note)
    try:
        import jsonschema
    except ImportError:
        print("FAIL: python package `jsonschema` missing. pip install jsonschema")
        return 2
    schema = bl.load(schema_path)
    v = jsonschema.Draft202012Validator(schema)
    for e in sorted(v.iter_errors(data), key=lambda e: list(e.absolute_path)):
        path = "/".join(str(p) for p in e.absolute_path) or "(root)"
        msg = e.message if len(e.message) < 220 else e.message[:220] + "..."
        if e.validator == "oneOf" and "variants" in path:
            msg = "logo variant incomplete: needs use, colorway, fill_map, files{svg,png{1x,2x,4x},pdf_cmyk}, aspect_ratio, clear_space, min_size (run logo-kit.py) or {not_applicable: reason}"
        errors.append(f"schema {path}: {msg}")

    # 2 version
    sv = str(data.get("schema_version", ""))
    if sv.split(".")[0] != bl.SCHEMA_VERSION.split(".")[0]:
        errors.append(f"schema_version '{sv}' incompatible with this skill ({bl.SCHEMA_VERSION})")

    # 3 placeholders, 4 refs, 5 pure black/white
    for path, s in bl.iter_strings(data):
        if path.startswith("accessibility.computed"):
            continue
        if bl.PLACEHOLDER_RE.search(s):
            errors.append(f"placeholder left at {path}: {s[:60]}")
            continue
        try:
            resolved = bl.resolve(data, s)
        except bl.RefError as e:
            errors.append(f"{path}: {e}")
            continue
        if len(s.split()) <= 4 and (PURE.search(s) or (resolved != s and PURE.search(resolved))):  # values, not prose
            errors.append(f"{path}: pure #000/#fff is banned; use a tinted ink or chalk token")
    for mode in ("light", "dark"):
        for kind, name, val in bl.role_items(data, mode):
            try:
                bl.parse_color(bl.color_of(data, val))
            except (ValueError, bl.RefError) as e:
                errors.append(f"color.roles.{mode}.{kind}.{name}: {e}")

    # 5b type floors and 2.1 fields
    def px(v, base):
        m = re.match(r"\s*(?:clamp\(\s*)?([\d.]+)\s*(rem|px)?", str(v))
        if not m:
            return None
        return float(m.group(1)) * (base if (m.group(2) or "rem") == "rem" else 1)
    media = data.get("typography", {}).get("media", {})
    web = media.get("web", {})
    base = px(web.get("base", "16px"), 1) or 16
    wmin = px(web.get("min_size", "0"), base)
    for n, st in web.get("steps", {}).items():
        sz = px(st.get("size"), base)
        if wmin and sz is not None and sz + 0.01 < wmin:
            errors.append(f"typography.media.web.steps.{n}: {st.get('size')} ({sz:.1f}px) is below min_size {web.get('min_size')} ({wmin:.1f}px)")
    for med, sc in media.items():
        if med == "web" or not isinstance(sc, dict):
            continue
        for n, st in sc.get("steps", {}).items():
            if isinstance(st.get("size"), (int, float)) and st["size"] < sc.get("min_size", 0):
                errors.append(f"typography.media.{med}.steps.{n}: {st['size']}{sc.get('unit', '')} is below min_size {sc['min_size']}")
    mr = data.get("accessibility", {}).get("min_ratio")
    if not mr:
        warns.append("accessibility.min_ratio missing (2.1): add {\"normal\": 4.5, \"large\": 3.0}")
    else:
        for r in data.get("accessibility", {}).get("required_pairs", []):
            if r["fg"].startswith("text.") and r["min"] < mr.get("large", 3):
                errors.append(f"required pair {r['fg']} on {r['bg']} needs {r['min']}:1, below accessibility.min_ratio.large {mr['large']}")
    if "provenance_required" not in data.get("imagery", {}):
        warns.append("imagery.provenance_required missing (2.1): set true unless the brand never uses third-party or generated imagery")

    # 6 computed contrast freshness
    acc = data.get("accessibility", {})
    if not errors:
        try:
            import contrast as ct
            fresh_pairs, fails = ct.compute_pairs(data)
            _, dv_fails = ct.compute_dataviz(data)
            fresh_logo, by_bg, by_bg_icon, logo_fails = ct.compute_logo(data)
            stored = {(p["mode"], p["fg"], p["bg"]): p["ratio"] for p in acc.get("contrast_pairs", [])}
            if not stored:
                errors.append("accessibility.contrast_pairs empty: run scripts/contrast.py")
            else:
                stale = [k for k in ((p["mode"], p["fg"], p["bg"]) for p in fresh_pairs)
                         if k not in stored or abs(stored[k] - next(p["ratio"] for p in fresh_pairs
                                                                     if (p["mode"], p["fg"], p["bg"]) == k)) > 0.01]
                if stale:
                    errors.append(f"contrast_pairs stale or hand-typed ({len(stale)} differ, e.g. {stale[0]}): rerun scripts/contrast.py")
            if data["logo"]["selection"].get("by_background") != by_bg:
                errors.append("logo.selection.by_background stale: rerun scripts/contrast.py")
            if by_bg_icon and data["logo"]["selection"].get("by_background_icon") != by_bg_icon:
                errors.append("logo.selection.by_background_icon stale: rerun scripts/contrast.py")
            if len(acc.get("logo_pairs", [])) != len(fresh_logo):
                errors.append("accessibility.logo_pairs stale: rerun scripts/contrast.py")
            errors += ["contrast: " + f for f in fails + dv_fails + logo_fails]
        except (bl.RefError, ValueError, KeyError) as e:
            errors.append(f"contrast computation failed: {e}")

    # 7 files
    if not a.no_files:
        def need(rel, where):
            if rel and not os.path.isfile(os.path.join(jdir, rel)):
                errors.append(f"missing file {rel} ({where})")
        lg = data.get("logo", {})
        need(lg.get("master", {}).get("file"), "logo.master.file")
        for vn, var in lg.get("variants", {}).items():
            f = var.get("files") if isinstance(var, dict) else None
            if not f:
                continue
            need(f.get("svg"), f"logo.variants.{vn}.files.svg")
            for k, p in f.get("png", {}).items():
                need(p, f"logo.variants.{vn}.files.png.{k}")
            if f.get("pdf_cmyk_missing"):
                warns.append(f"logo.variants.{vn}: CMYK PDF not generated (ghostscript missing)")
            else:
                need(f.get("pdf_cmyk"), f"logo.variants.{vn}.files.pdf_cmyk")
        for fam, spec in data.get("typography", {}).get("families", {}).items():
            for w, p in spec.get("files", {}).items():
                need(p, f"typography.families.{fam}.files.{w}")
            if not spec.get("files") and spec.get("source") != "system":
                warns.append(f"typography.families.{fam} ({spec.get('name')}): no local font files; "
                             "print, video and slide renders need them in fonts/")
            lic = spec.get("licence", {}).get("file")
            if lic:
                need(lic, f"typography.families.{fam}.licence.file")
            elif spec.get("source") != "system":
                warns.append(f"typography.families.{fam}: licence.file not set (keep the licence text with the fonts)")

    # 8 warnings
    approx = [f"{g}.{n}" for g, n, e in bl.palette(data) if str(e.get("cmyk_source", "")).startswith("approximate")]
    if approx:
        warns.append(f"{len(approx)} colours have approximate CMYK (no printer-proofed values / Pantone yet)")
    if "channels" in data.get("layout", {}):
        warns.append("layout.channels: " + data["layout"]["channels"].get("verified", "recheck platform specs before posting"))

    if not a.quiet:
        for w in warns:
            print("WARN  " + w)
    for e in errors:
        print("ERROR " + e)
    if errors:
        print(f"\nFAIL: {len(errors)} error(s), {len(warns)} warning(s). Consumers must not use this brand until fixed.")
        return 1
    print(f"\nPASS: {data['meta']['brand']} v{data['meta']['version']} (schema {sv}), {len(warns)} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
