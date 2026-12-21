#!/usr/bin/env python3
"""
Export a brand-standards.json into a Google DESIGN.md (Stitch) spec file.

DESIGN.md format: https://github.com/google-labs-code/design.md  (Apache-2.0, alpha)
A single portable file = YAML frontmatter (machine-readable tokens) + markdown body
(human-readable rationale). Other AI design tools (Stitch, etc.) consume it directly.

Usage:
    python3 scripts/export-design-md.py brand-standards.json > DESIGN.md
    python3 scripts/export-design-md.py brand-standards.json -o DESIGN.md
"""
import json
import os
import re
import sys
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402

DATA = {}


def load(path):
    with open(path) as f:
        return json.load(f)


def is_placeholder(v):
    return isinstance(v, str) and ("{{" in v or v.strip() == "")


def clean(v, default=""):
    """Return a real value or the default if it's a template placeholder."""
    if v is None or is_placeholder(v):
        return default
    return v


def dimension(size):
    """DESIGN.md fontSize/spacing want a single Dimension, not clamp().
    Pull a representative fixed value out of clamp(min,pref,max) -> max."""
    if not isinstance(size, str):
        return size
    m = re.search(r"clamp\(\s*[^,]+,\s*[^,]+,\s*([^)]+)\)", size)
    if m:
        return m.group(1).strip()
    return size.strip()


def yaml_str(s):
    """Quote a scalar for YAML if needed."""
    s = str(s)
    if s == "":
        return '""'
    if re.search(r'[:#{}\[\],&*?|<>=!%@`"\']', s) or s != s.strip():
        return json.dumps(s)  # JSON string is valid YAML
    return s


def emit_colors(data):
    """Flatten every palette entry (brand, neutral, semantic, dataviz) into a flat hex table."""
    out = {}
    for group, name, spec in bl.palette(data):
        hexv = clean(spec.get("hex"))
        if hexv:
            out[name] = hexv
    return out


def emit_typography(data):
    """Map scale steps -> DESIGN.md typography composite tokens.
    Web steps keep their names; the slides scale (fixed 1920x1080 canvas, px) is added as slides-<step>
    so deck reviewers (impeccable, critique) see 96px titles as on-scale, not an off-ramp."""
    typ = data.get("typography", {})
    web = typ.get("media", {}).get("web", {}).get("steps") or typ.get("scale", {}).get("steps", {})
    out = _type_tokens(typ, web)
    sl = typ.get("media", {}).get("slides") or {}
    out.update(_type_tokens(typ, sl.get("steps") or {}, prefix="slides-", unit=sl.get("unit", "px")))
    return out


def _type_tokens(typ, steps, prefix="", unit=""):
    out = {}
    fams = typ.get("families", {})
    fam_stack = {k: clean(v.get("stack")) for k, v in fams.items()}
    for name, step in steps.items():
        if not isinstance(step, dict):
            continue
        fam_key = step.get("family", "body")
        token = {}
        stack = fam_stack.get(fam_key)
        if stack:
            token["fontFamily"] = stack
        size = dimension(clean(step.get("size")))
        if isinstance(size, (int, float)) and unit:
            size = f"{size:g}{unit}"
        if size:
            token["fontSize"] = size
        if step.get("weight"):
            token["fontWeight"] = step["weight"]
        if clean(step.get("lh")):
            token["lineHeight"] = clean(step.get("lh"))
        if clean(step.get("tracking")):
            token["letterSpacing"] = clean(step.get("tracking"))
        if token:
            out[prefix + name] = token
    return out


def emit_rounded(data):
    out = {}
    for k, v in data.get("radius", {}).items():
        if k == "note":
            continue
        v = clean(v)
        if v:
            out[k] = v
    return out


def emit_spacing(data):
    out = {}
    for k, v in data.get("spacing", {}).get("scale", {}).items():
        v = clean(v)
        if v:
            out[k] = v
    return out


def reref(val):
    """Colour refs become DESIGN.md {colors.<name>} refs; every other ref
    ({border.hairline}, {elevation.md}, {radius.sm}, {roles.light.text.body} ...) is
    resolved to its literal value so nothing dangles in the export."""
    if not isinstance(val, str):
        return val
    names = set(emit_colors(DATA))

    def sub(m):
        path = m.group(1)
        node, ok = bl.lookup(DATA, path)
        if ok and isinstance(node, dict) and "hex" in node and path.split(".")[-1] in names:
            return "{colors.%s}" % path.split(".")[-1]
        resolved = bl.resolve(DATA, m.group(0))
        for n, h in emit_colors(DATA).items():  # role -> palette name when it is a palette colour
            if resolved.upper() == h.upper() and REF_ONLY.fullmatch(val.strip()):
                return "{colors.%s}" % n
        return resolved
    return bl.REF_RE.sub(sub, val)


REF_ONLY = re.compile(r"\{[^}]+\}")


def emit_components(data):
    out = {}
    comps = data.get("components", {})
    for cname, spec in comps.items():
        if not isinstance(spec, dict):
            continue
        # button has nested primary/secondary; flatten to button-primary etc.
        nested = {k: v for k, v in spec.items() if isinstance(v, dict)}
        if nested:
            for variant, vspec in nested.items():
                toks = {}
                for k, v in vspec.items():
                    v = reref(clean(v))
                    if v:
                        toks[k] = v
                if toks:
                    out[f"{cname}-{variant}"] = toks
        else:
            toks = {}
            for k, v in spec.items():
                if k == "rule":
                    continue
                v = reref(clean(v))
                if v:
                    toks[k] = v
            if toks:
                out[cname] = toks
    return out


def dump_yaml(name, value, indent=0):
    pad = "  " * indent
    lines = []
    if isinstance(value, dict):
        lines.append(f"{pad}{name}:")
        for k, v in value.items():
            lines += dump_yaml(k, v, indent + 1)
    else:
        lines.append(f"{pad}{yaml_str(name)}: {yaml_str(value)}")
    return lines


def build_frontmatter(data):
    meta = data.get("meta", {})
    fm = []
    fm.append("---")
    fm.append('version: "alpha"')
    fm.append(f'name: {yaml_str(clean(meta.get("brand"), "Untitled Brand"))}')
    desc = clean(meta.get("tagline")) or clean(meta.get("industry"))
    if desc:
        fm.append(f"description: {yaml_str(desc)}")

    colors = emit_colors(data)
    if colors:
        fm.append("colors:")
        for k, v in colors.items():
            fm.append(f"  {yaml_str(k)}: {yaml_str(v)}")

    typ = emit_typography(data)
    if typ:
        fm.append("typography:")
        for tname, toks in typ.items():
            fm.append(f"  {yaml_str(tname)}:")
            for k, v in toks.items():
                fm.append(f"    {k}: {yaml_str(v)}")

    rounded = emit_rounded(data)
    if rounded:
        fm.append("rounded:")
        for k, v in rounded.items():
            fm.append(f"  {yaml_str(k)}: {yaml_str(v)}")

    spacing = emit_spacing(data)
    if spacing:
        fm.append("spacing:")
        for k, v in spacing.items():
            fm.append(f"  {yaml_str(k)}: {yaml_str(v)}")

    comps = emit_components(data)
    if comps:
        fm.append("components:")
        for cname, toks in comps.items():
            fm.append(f"  {yaml_str(cname)}:")
            for k, v in toks.items():
                fm.append(f"    {k}: {yaml_str(v)}")

    fm.append("---")
    return "\n".join(fm)


def bullet_list(items):
    return "\n".join(f"- {i}" for i in items if i and not is_placeholder(i))


def build_body(data):
    meta = data.get("meta", {})
    color = data.get("color", {})
    typ = data.get("typography", {})
    spacing = data.get("spacing", {})
    md = []

    # 1. Overview
    md.append("## Overview\n")
    name = clean(meta.get("brand"), "This brand")
    industry = clean(meta.get("industry"))
    personality = [p for p in meta.get("personality", []) if not is_placeholder(p)]
    aud = meta.get("audience", {})
    parts = []
    atmosphere = clean(meta.get("atmosphere"))
    if atmosphere:
        parts.append(atmosphere)
    if industry:
        parts.append(f"{name} operates in {industry}.")
    if personality:
        parts.append(f"Personality: {', '.join(personality)}.")
    aprim = clean(aud.get("primary"))
    amind = clean(aud.get("mindset"))
    if aprim:
        parts.append(f"Primary audience: {aprim}." + (f" Mindset: {amind}." if amind else ""))
    voice = data.get("voice") or meta.get("voice", {})
    vtone = clean(voice.get("tone"))
    if vtone:
        parts.append(f"Voice and tone: {vtone.rstrip('.')}.")
    md.append(" ".join(parts) if parts else f"{name} design system.")
    md.append("")

    # 2. Colors
    md.append("## Colors\n")
    strat = color.get("strategy")
    if isinstance(strat, dict):
        md.append(f"**{strat.get('name', '')}.** {clean(strat.get('rationale'))} {clean(strat.get('proportion'))}".strip() + "\n")
    elif clean(strat):
        md.append(clean(strat) + "\n")
    note = clean(color.get("note"))
    if note:
        md.append(note + "\n")
    roles = []
    for group in ("brand", "neutral", "semantic"):
        for cn, spec in color.get(group, {}).items():
            if isinstance(spec, dict):
                role = clean(spec.get("role"))
                hexv = clean(spec.get("hex"))
                if role or hexv:
                    roles.append(f"`{cn}` ({hexv}) — {role}".rstrip(" —"))
    if roles:
        md.append(bullet_list(roles))
    prop = clean(color.get("proportion"))
    if prop:
        md.append("\n" + prop)
    md.append("")

    # 3. Typography
    md.append("## Typography\n")
    fams = typ.get("families", {})
    for fk, fv in fams.items():
        stack = clean(fv.get("stack"))
        role = clean(fv.get("role"))
        if stack:
            md.append(f"- **{fk}** — `{stack}`" + (f" — {role}" if role else ""))
    scale = typ.get("media", {}).get("web") or typ.get("scale", {})
    ratio = clean(str(scale.get("ratio", "")))
    base = clean(scale.get("base"))
    if ratio or base:
        md.append(f"\nScale: ratio {ratio}, base {base}.")
    if typ.get("media", {}).get("slides"):
        md.append("- slides: frontmatter tokens `slides-*` are the deck scale in px on a 1920x1080 canvas "
                  "(on-scale for decks; do not convert to the web rem scale).")
    for medium, sc in typ.get("media", {}).items():
        if medium != "web":
            md.append(f"- {medium}: " + ", ".join(f"{n} {st['size']}{sc.get('unit', '')}" for n, st in sc.get("steps", {}).items())
                      + f" (min {sc.get('min_size')}{sc.get('unit', '')})")
    measure = clean(scale.get("measure"))
    if measure:
        md.append(measure)
    md.append("")

    # 4. Layout
    md.append("## Layout\n")
    sys_ = clean(spacing.get("system"))
    if sys_:
        md.append(sys_ + "\n")
    lay = data.get("layout", {})
    cont = lay.get("web", {}).get("containers") or spacing.get("container", {})
    cont_lines = [f"`{k}` {clean(v)}" for k, v in cont.items() if clean(v)]
    if cont_lines:
        md.append("Containers: " + " · ".join(cont_lines) + ".")
    secp = lay.get("web", {}).get("section_padding") or spacing.get("section_padding", {})
    if secp:
        md.append("Section padding: " + " · ".join(f"{k} {clean(v)}" for k, v in secp.items() if clean(v)) + ".")
    if lay.get("print"):
        pr = lay["print"]
        md.append(f"Print: bleed {pr.get('bleed_mm')}mm ({pr.get('bleed_in')}in), safe margin {pr.get('safe_margin_mm')}mm, {pr.get('color_mode', '')}.")
    if lay.get("video"):
        v = lay["video"]
        md.append(f"Video: {v['canvas_px'][0]}x{v['canvas_px'][1]}, action-safe {v['action_safe_pct']}%, title-safe {v['title_safe_pct']}%.")
    if lay.get("social"):
        md.append("Social safe zones: " + "; ".join(f"{k} {f['canvas_px'][0]}x{f['canvas_px'][1]} inset {f['safe_px']['top']}/{f['safe_px']['right']}/{f['safe_px']['bottom']}/{f['safe_px']['left']}"
                                                   for k, f in lay["social"].get("formats", {}).items()) + ".")
    md.append("")

    # 5. Elevation & Depth
    md.append("## Elevation & Depth\n")
    elev = data.get("elevation", {})
    enote = clean(elev.get("note"))
    if enote:
        md.append(enote)
    elines = [f"`{k}` `{clean(v)}`" for k, v in elev.items() if k != "note" and clean(v)]
    if elines:
        md.append("\n" + bullet_list(elines))
    md.append("")

    # 6. Shapes
    md.append("## Shapes\n")
    radius = data.get("radius", {})
    rnote = clean(radius.get("note"))
    rlines = [f"`{k}` {clean(v)}" for k, v in radius.items() if k != "note" and clean(v)]
    if rlines:
        md.append("Corner radius: " + " · ".join(rlines) + ".")
    if rnote:
        md.append(rnote)
    md.append("")

    # 7. Components
    md.append("## Components\n")
    comps = data.get("components", {})
    for cname, spec in comps.items():
        if isinstance(spec, dict) and clean(spec.get("rule")):
            md.append(f"- **{cname}** — {clean(spec.get('rule'))}")
    md.append("\nToken values for each component live in the frontmatter `components` block.")
    md.append("")

    # 8. Do's and Don'ts
    md.append("## Do's and Don'ts\n")
    do = [d for d in voice.get("do", []) if not is_placeholder(d)]
    dont = [d for d in voice.get("dont", []) if not is_placeholder(d)]
    a11y = data.get("accessibility", {})
    img = data.get("imagery", {})
    md.append("**Do**")
    do_all = do + [
        clean(a11y.get("contrast_min")) and f"Meet {clean(a11y.get('contrast_min'))}.",
        clean(a11y.get("focus")),
        clean(img.get("principle")),
    ]
    md.append(bullet_list([x for x in do_all if x]))
    md.append("\n**Don't**")
    dont_all = dont + [s for s in img.get("strictly_prohibited", []) if not is_placeholder(s)]
    md.append(bullet_list(dont_all))
    md.append("")

    # Extra: Imagery (our differentiator — DESIGN.md preserves unknown sections)
    if img:
        md.append("## Imagery\n")
        if clean(img.get("principle")):
            md.append(clean(img.get("principle")) + "\n")
        sp = [(f"{s['rank']}. {s['source']}: {s['use_for']}" if isinstance(s, dict) else s) for s in img.get("source_priority", [])]
        sp = [s for s in sp if not is_placeholder(s)]
        if sp:
            md.append("**Source priority**")
            md.append(bullet_list(sp))
        chk = [s for s in img.get("checklist", []) if not is_placeholder(s)]
        if chk:
            md.append("\n**Appropriateness gate**")
            md.append(bullet_list(chk))
        md.append("")

    return "\n".join(md)


def main():
    ap = argparse.ArgumentParser(description="Export brand-standards.json -> DESIGN.md")
    ap.add_argument("json_path")
    ap.add_argument("-o", "--output")
    args = ap.parse_args()

    data = load(args.json_path)
    DATA.clear()
    DATA.update(data)
    left = [p for p, v in bl.iter_strings(data) if bl.PLACEHOLDER_RE.search(v)]
    if left:
        sys.exit(f"ERROR: {len(left)} unfilled placeholders (e.g. {left[0]}). Fill the JSON first; nothing written.")
    if not emit_colors(data).get("primary"):
        sys.exit("ERROR: no color.brand.primary hex. DESIGN.md requires a primary colour; nothing written.")
    try:
        out = build_frontmatter(data) + "\n\n" + build_body(data)
    except bl.RefError as e:
        sys.exit(f"ERROR: {e}. Fix the reference; nothing written.")
    dangling = re.findall(r"\{(?!colors\.)[a-z][\w\-]*\.[\w.\-]+\}", out)
    if dangling:
        sys.exit(f"ERROR: unresolved references in export: {sorted(set(dangling))[:5]}")

    if args.output:
        with open(args.output, "w") as f:
            f.write(out + "\n")
        print(f"Wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(out + "\n")


if __name__ == "__main__":
    main()
