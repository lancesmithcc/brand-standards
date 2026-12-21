#!/usr/bin/env python3
"""Compute every contrast number in a brand-standards.json. Never hand-type them.

  python3 contrast.py brand-standards.json            # derive + compute + write back
  python3 contrast.py brand-standards.json --check    # compute, write nothing, exit 1 on failures
  python3 contrast.py brand-standards.json pick --bg '#7A8F99'   # which logo variant for this ground?

What "derive + compute" writes:
  color.*.*.rgb / .oklch         for every palette entry
  color.*.*.cmyk / .cmyk_source  only where no CMYK was specified (flagged approximate)
  accessibility.contrast_pairs   every text/ui role x every bg role, both modes
  accessibility.dataviz_pairs    categorical series vs bg.page, both modes
  accessibility.logo_pairs       every logo variant x every bg role, both modes
  logo.selection.by_background(_icon)  "<mode>.<bg-role>" -> variant. Rule: walk
                                 logo.selection.preference (or icon_preference); take the first
                                 variant whose weakest fill reaches its threshold: min_ratio_colour
                                 (default 4.5) for full-colour/reversed, min_ratio (3) for mono.
                                 logo.selection.overrides {"light.primary": "mono-light"} are tried
                                 first and must still pass.
  accessibility.computed         timestamp + list of failing required pairs
Exit status 1 if any required pair or any background has no compliant logo variant.
"""
import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402

MODES = ("light", "dark")


def derive_palette(data):
    notes = []
    for group, name, entry in bl.palette(data):
        rgb = bl.parse_color(entry["hex"])[:3]
        entry["hex"] = bl.to_hex(rgb)
        entry["rgb"] = "%d,%d,%d" % rgb
        entry["oklch"] = bl.oklch_str(rgb)
        if entry.get("cmyk") and entry.get("cmyk_source", "specified") == "specified":
            entry["cmyk_source"] = "specified"
            continue
        cmyk, method = bl.cmyk_approx(rgb)
        entry["cmyk"] = cmyk
        entry["cmyk_source"] = "approximate:" + method
        if not entry.get("pantone"):
            entry.setdefault("pantone", None)
        notes.append(f"{group}.{name}")
    return notes


def role_hex(data, mode, kind, name):
    roles = data["color"]["roles"][mode]
    return bl.color_of(data, roles[kind][name])


def bg_roles(data, mode):
    return {n: bl.color_of(data, v) for k, n, v in bl.role_items(data, mode) if k == "bg"}


def fg_roles(data, mode):
    return {f"{k}.{n}": bl.color_of(data, v) for k, n, v in bl.role_items(data, mode) if k in ("text", "ui")}


def required_index(data):
    idx = {}
    for r in data.get("accessibility", {}).get("required_pairs", []):
        for m in r.get("modes", list(MODES)):
            idx[(m, r["fg"], r["bg"])] = r["min"]
    return idx


def compute_pairs(data):
    req = required_index(data)
    pairs, failures = [], []
    for mode in MODES:
        bgs = bg_roles(data, mode)
        fgs = fg_roles(data, mode)
        for fg_name, fg_hex in fgs.items():
            for bg_name, bg_hex in bgs.items():
                ratio = bl.contrast(fg_hex, bg_hex)
                need = req.get((mode, fg_name, "bg." + bg_name))
                ok = None if need is None else ratio >= need
                pairs.append({
                    "mode": mode, "fg": fg_name, "bg": "bg." + bg_name,
                    "fg_hex": fg_hex, "bg_hex": bg_hex, "ratio": ratio,
                    "aa": ratio >= 4.5, "aa_large": ratio >= 3.0, "aaa": ratio >= 7.0,
                    "required_min": need, "pass": ok,
                })
                if ok is False:
                    failures.append(f"{mode}: {fg_name} on bg.{bg_name} = {ratio}:1 (needs {need}:1)")
    missing = [k for k in req if not any(p["mode"] == k[0] and p["fg"] == k[1] and p["bg"] == k[2] for p in pairs)]
    for m, f, b in missing:
        failures.append(f"{m}: required pair {f} on {b} names a role that does not exist")
    return pairs, failures


def compute_dataviz(data):
    out, failures = [], []
    cats = data["color"]["dataviz"].get("categorical", [])
    for mode in MODES:
        page = bg_roles(data, mode)["page"]
        for i, ref in enumerate(cats):
            hexv = bl.color_of(data, ref)
            r = bl.contrast(hexv, page)
            out.append({"mode": mode, "series": i + 1, "color": ref, "hex": hexv, "bg_hex": page,
                        "ratio": r, "graphic_ok": r >= 3.0})
            if mode == "light" and r < 3.0:
                failures.append(f"dataviz series {i + 1} ({hexv}) on light page = {r}:1 (needs 3:1)")
    return out, failures


def variant_fills(data, variant):
    fm = variant.get("fill_map") or {}
    return sorted({bl.color_of(data, v) for v in fm.values()})


def logo_variants(data):
    return {k: v for k, v in data["logo"]["variants"].items() if "not_applicable" not in v}


def variant_min_ratio(data, variant, bg_hex):
    fills = variant_fills(data, variant)
    if not fills:
        return None, None
    worst = min(fills, key=lambda f: bl.contrast(f, bg_hex))
    return bl.contrast(worst, bg_hex), worst


def threshold(sel, variant):
    """Colour-carrying variants (full-colour, reversed) must clear min_ratio_colour so the
    brand colour reads as itself; one-colour variants need min_ratio (WCAG 1.4.11, 3:1)."""
    if variant.get("colorway") in ("full-colour", "reversed"):
        return sel.get("min_ratio_colour", 4.5)
    return sel.get("min_ratio", 3)


def pick_variant(data, bg_hex, candidates=None, key=None):
    sel = data["logo"]["selection"]
    variants = logo_variants(data)
    order = candidates or sel.get("preference", list(variants))
    override = (sel.get("overrides") or {}).get(key) if key else None
    if override:
        order = [override] + [o for o in order if o != override]
    scored = []
    for name in order:
        v = variants.get(name)
        if not v:
            continue
        r, worst = variant_min_ratio(data, v, bg_hex)
        if r is None:
            continue
        scored.append((name, r, worst))
        if r >= threshold(sel, v):
            return name, r, worst, scored
    best = max(scored, key=lambda s: s[1]) if scored else (None, None, None)
    return None, best[1], best[2], scored


def compute_logo(data):
    pairs, by_bg, by_bg_icon, failures = [], {}, {}, []
    variants = logo_variants(data)
    icon_pref = data["logo"]["selection"].get("icon_preference")
    for mode in MODES:
        for bg_name, bg_hex in bg_roles(data, mode).items():
            for vname, v in variants.items():
                r, worst = variant_min_ratio(data, v, bg_hex)
                if r is None:
                    continue
                pairs.append({"mode": mode, "variant": vname, "bg": "bg." + bg_name, "bg_hex": bg_hex,
                              "weakest_fill": worst, "ratio": r,
                              "needs": threshold(data["logo"]["selection"], v),
                              "ok": r >= threshold(data["logo"]["selection"], v)})
            name, r, worst, _ = pick_variant(data, bg_hex, key=f"{mode}.{bg_name}")
            key = f"{mode}.{bg_name}"
            if name:
                by_bg[key] = name
            else:
                by_bg[key] = "plate-required"
                if variants:
                    failures.append(f"logo: no variant reaches the min ratio on {key} ({bg_hex}); best {r}:1")
            if icon_pref:
                iname, ir, _, _ = pick_variant(data, bg_hex, icon_pref, key=f"icon:{mode}.{bg_name}")
                by_bg_icon[key] = iname or "plate-required"
    return pairs, by_bg, by_bg_icon, failures


def run(path, write=True):
    data = bl.load(path)
    approx = derive_palette(data)
    pairs, f1 = compute_pairs(data)
    dv, f2 = compute_dataviz(data)
    lp, by_bg, by_bg_icon, f3 = compute_logo(data)
    failures = f1 + f2 + f3
    acc = data.setdefault("accessibility", {})
    acc["contrast_pairs"] = pairs
    acc["dataviz_pairs"] = dv
    acc["logo_pairs"] = lp
    acc["computed"] = {
        "by": "scripts/contrast.py",
        "at": datetime.datetime.now().replace(microsecond=0).isoformat(),
        "pairs": len(pairs), "failures": failures,
        "cmyk_approximated": approx,
    }
    data["logo"]["selection"]["by_background"] = by_bg
    if by_bg_icon:
        data["logo"]["selection"]["by_background_icon"] = by_bg_icon
    if write:
        bl.save(path, data)

    req = [p for p in pairs if p["required_min"] is not None]
    print(f"{'mode':5} {'foreground':22} {'background':14} {'ratio':>7}  need  result")
    for p in req:
        print(f"{p['mode']:5} {p['fg']:22} {p['bg']:14} {p['ratio']:>6.2f}:1 {p['required_min']:>4}  "
              f"{'PASS' if p['pass'] else 'FAIL'}")
    print(f"\n{len(pairs)} role pairs computed ({len(req)} required), {len(dv)} dataviz pairs, {len(lp)} logo pairs.")
    if by_bg:
        print("Logo variant per background: " + ", ".join(f"{k}={v}" for k, v in by_bg.items()))
    if by_bg_icon:
        print("Icon variant per background: " + ", ".join(f"{k}={v}" for k, v in by_bg_icon.items()))
    if approx:
        print(f"CMYK approximated for {len(approx)} colours (flagged cmyk_source=approximate:*). "
              "Replace with printer-proofed CMYK/Pantone before print runs.")
    if failures:
        print("\nFAILURES:")
        for f in failures:
            print("  - " + f)
        return 1
    print("\nAll required pairs pass." + (" Written to " + path if write else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path")
    ap.add_argument("command", nargs="?", choices=["pick"], help="pick: choose a logo variant for --bg")
    ap.add_argument("--bg", help="background colour for pick (#RRGGBB)")
    ap.add_argument("--icon", action="store_true", help="pick among logo.selection.icon_preference")
    ap.add_argument("--check", action="store_true", help="compute only; do not write")
    a = ap.parse_args()
    try:
        if a.command == "pick":
            if not a.bg:
                ap.error("pick needs --bg '#RRGGBB'")
            data = bl.load(a.json_path)
            cands = data["logo"]["selection"].get("icon_preference") if a.icon else None
            name, r, worst, scored = pick_variant(data, a.bg, cands)
            for n, rr, w in scored:
                print(f"  {n:12} weakest fill {w} -> {rr}:1")
            if name:
                print(f"USE {name} ({r}:1 on {a.bg})")
                return 0
            print(f"NO VARIANT reaches its threshold on {a.bg} "
                  f"(best {r}:1). Use a solid plate: {data['logo']['selection']['photo_rule']}")
            return 1
        return run(a.json_path, write=not a.check)
    except (bl.RefError, ValueError, KeyError) as e:
        print(f"ERROR: {e.__class__.__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
