#!/usr/bin/env python3
"""Build the logo kit from one master and register it in brand-standards.json.

  python3 logo-kit.py brand-standards.json --master path/to/logo.svg [--icon-fill '#254acb']
  python3 logo-kit.py brand-standards.json --master logo.png          # traced first

Master:
  .svg  used as-is (flat fills only; gradients/images/text elements are refused).
  .png/.jpg  traced to SVG with `vtracer` (colour) or, if absent, `potrace` run once per
             colour layer (needs Pillow + ImageMagick or Pillow only). Neither -> exit 2.
Variants written (recoloured by rewriting fill/stroke values, never CSS filters):
  primary, reversed, mono-dark, mono-light, icon, icon-reversed, icon-mono-light, wordmark
  icon / wordmark need --icon-fill (master fill hex that belongs to the mark) or
  --icon-ids; without it they are registered as not_applicable and the run warns.
Per variant: SVG (cropped tight), PNG @1x/@2x/@4x (rsvg-convert, else inkscape),
CMYK PDF (rsvg-convert -> ghostscript DeviceCMYK, ICC approximate).
Registers files, fill_map, aspect_ratio, clear_space (x = tallest wordmark text line,
measured from pixels) and min_size defaults into logo.variants. Run contrast.py next.
"""
import argparse
import copy
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
SHAPES = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}
BANNED = {"linearGradient", "radialGradient", "image", "text", "pattern", "filter"}
PNG_WIDTHS = {"lockup": 600, "icon": 256}
MIN_SIZE = {"lockup": (120, 25), "icon": (24, 6), "wordmark": (100, 20)}


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


def tag(el):
    return el.tag.split("}")[-1]


def norm_hex(v):
    v = (v or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    return v if re.fullmatch(r"#[0-9a-f]{6}", v) else None


# ------------------------------------------------------------ tools
def find_rasteriser():
    if shutil.which("rsvg-convert"):
        return "rsvg"
    if shutil.which("inkscape"):
        return "inkscape"
    die("no SVG rasteriser. Install librsvg (brew install librsvg) or inkscape.")


def rasterise(svg_path, png_path, width, tool):
    if tool == "rsvg":
        cmd = ["rsvg-convert", "-w", str(width), "-o", png_path, svg_path]
    else:
        cmd = ["inkscape", svg_path, "--export-type=png", f"--export-filename={png_path}", f"--export-width={width}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(png_path):
        die(f"rasterising {svg_path} failed: {r.stderr.strip()}")


def cmyk_pdf(svg_path, pdf_path, tool):
    if not shutil.which("gs"):
        print("  WARN no ghostscript: CMYK PDF skipped (brew install ghostscript)")
        return False
    with tempfile.TemporaryDirectory() as td:
        rgb = os.path.join(td, "rgb.pdf")
        if tool == "rsvg":
            cmd = ["rsvg-convert", "-f", "pdf", "-o", rgb, svg_path]
        else:
            cmd = ["inkscape", svg_path, "--export-type=pdf", f"--export-filename={rgb}"]
        if subprocess.run(cmd, capture_output=True).returncode != 0:
            die(f"PDF export failed for {svg_path}")
        r = subprocess.run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=pdfwrite",
                            "-sColorConversionStrategy=CMYK", "-sProcessColorModel=DeviceCMYK",
                            "-dCompatibilityLevel=1.6", "-o", pdf_path, rgb], capture_output=True, text=True)
        if r.returncode != 0:
            die("ghostscript CMYK conversion failed: " + r.stderr.strip()[:300])
    return True


# ------------------------------------------------------------ tracing
def trace(png, out_svg):
    if shutil.which("vtracer"):
        r = subprocess.run(["vtracer", "--input", png, "--output", out_svg, "--colormode", "color",
                            "--mode", "spline", "--filter_speckle", "8", "--color_precision", "6"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return "traced-vtracer"
        die("vtracer failed: " + r.stderr.strip())
    if not shutil.which("potrace"):
        die("master is a raster image and neither `vtracer` (cargo install vtracer) nor "
            "`potrace` (brew install potrace) is installed. Supply an SVG master or install one.")
    try:
        from PIL import Image
    except ImportError:
        die("potrace tracing needs Pillow (pip install Pillow)")
    im = Image.open(png).convert("RGBA")
    scale = 1
    if max(im.size) < 1500:  # trace at a usable resolution
        scale = 1500 / max(im.size)
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    w, h = im.size
    px = im.load()
    # ink = opaque and not near-white; quantise ink pixels to a few layers
    ink = Image.new("RGB", (w, h), (255, 255, 255))
    mask_any = Image.new("L", (w, h), 0)
    ip, mp = ink.load(), mask_any.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 127 and not (r > 240 and g > 240 and b > 240):
                ip[x, y] = (r, g, b)
                mp[x, y] = 255
    q = ink.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    qp = q.load()
    counts = {}
    for y in range(h):
        for x in range(w):
            if mp[x, y]:
                counts[qp[x, y]] = counts.get(qp[x, y], 0) + 1
    total = sum(counts.values()) or 1
    col = lambda i: tuple(pal[i * 3:i * 3 + 3])  # noqa: E731
    reps = {}  # merge anti-aliasing shades into the dominant nearby colour
    for i, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        near = [r for r in reps if sum((a - b) ** 2 for a, b in zip(col(i), col(r))) < 1200]
        if near:
            reps[near[0]].add(i)
        elif n / total > 0.01:
            reps[i] = {i}
    paths = []
    with tempfile.TemporaryDirectory() as td:
        for i, members in reps.items():
            m = Image.new("1", (w, h), 1)
            mpx = m.load()
            for y in range(h):
                for x in range(w):
                    if mp[x, y] and qp[x, y] in members:
                        mpx[x, y] = 0
            pbm, svg = os.path.join(td, f"l{i}.pbm"), os.path.join(td, f"l{i}.svg")
            m.save(pbm)
            r = subprocess.run(["potrace", "-s", "--flat", "-o", svg, pbm], capture_output=True, text=True)
            if r.returncode != 0:
                die("potrace failed: " + r.stderr.strip())
            hexc = "#%02x%02x%02x" % col(i)
            t = ET.parse(svg).getroot()
            for g in t.iter():
                if tag(g) == "g":
                    g.set("fill", hexc)
                    paths.append(ET.tostring(g, encoding="unicode"))
                    break
    vb = f"0 0 {w} {h}"
    with open(out_svg, "w") as f:
        f.write(f'<svg xmlns="{SVG_NS}" viewBox="{vb}" width="{w}" height="{h}">' + "".join(paths) + "</svg>")
    return "traced-potrace"


# ------------------------------------------------------------ svg ops
def load_svg(path):
    tree = ET.parse(path)
    root = tree.getroot()
    for el in root.iter():
        if tag(el) in BANNED:
            die(f"master contains <{tag(el)}>. Recolouring needs flat vector fills; "
                "outline text and flatten gradients/images first.")
    return root


def effective_fill(el, parents):
    for node in [el] + parents[::-1]:
        st = node.get("style", "")
        m = re.search(r"fill\s*:\s*([^;]+)", st)
        if m:
            return m.group(1).strip()
        if node.get("fill"):
            return node.get("fill")
    return "#000000"


def shapes_with_fill(root):
    out = []

    def walk(node, parents):
        for ch in list(node):
            if tag(ch) in SHAPES:
                out.append((ch, effective_fill(ch, parents + [node])))
            walk(ch, parents + [node])
    walk(root, [])
    return out


def master_fills(root):
    fills = []
    for _, f in shapes_with_fill(root):
        h = norm_hex(f)
        if f != "none" and not h:
            die(f"unsupported fill '{f}' in master (use hex fills)")
        if h and h not in fills:
            fills.append(h)
    return fills


def recolour(root, fmap):
    """fmap: master hex -> target hex. Rewrites fill/stroke attrs and style props."""
    r = copy.deepcopy(root)

    def sub(v):
        h = norm_hex(v)
        return fmap.get(h, v) if h else v
    for el in r.iter():
        for attr in ("fill", "stroke"):
            if el.get(attr):
                el.set(attr, sub(el.get(attr)))
        st = el.get("style")
        if st:
            el.set("style", re.sub(r"(fill|stroke)\s*:\s*([^;]+)", lambda m: f"{m.group(1)}:{sub(m.group(2))}", st))
    # shapes relying on default black
    for el, f in shapes_with_fill(r):
        if not el.get("fill") and "fill" not in (el.get("style") or "") and norm_hex(f) == "#000000" and "#000000" in fmap:
            el.set("fill", fmap["#000000"])
    return r


def keep_only(root, keep_fn):
    r = copy.deepcopy(root)

    def prune(node, parents):
        for ch in list(node):
            if tag(ch) in SHAPES:
                if not keep_fn(ch, effective_fill(ch, parents + [node])):
                    node.remove(ch)
            else:
                prune(ch, parents + [node])
    prune(r, [])
    return r


def write_svg(root, path):
    ET.ElementTree(root).write(path, encoding="unicode", xml_declaration=False)


def alpha_bbox(svg_path, tool, width=2000):
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "b.png")
        rasterise(svg_path, png, width, tool)
        im = Image.open(png).convert("RGBA")
        a = im.getchannel("A")
        return a.getbbox(), im.size, a


def crop_to_content(root, tool):
    """Tight viewBox around drawn pixels."""
    vb = [float(x) for x in re.split(r"[ ,]+", root.get("viewBox", "").strip())] if root.get("viewBox") else \
        [0, 0, float(root.get("width", "100").rstrip("px")), float(root.get("height", "100").rstrip("px"))]
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "c.svg")
        root.set("viewBox", " ".join(f"{v:g}" for v in vb))
        root.set("width", f"{vb[2]:g}")
        root.set("height", f"{vb[3]:g}")
        write_svg(root, p)
        bbox, (W, H), _ = alpha_bbox(p, tool)
    if not bbox:
        die("variant renders empty (check --icon-fill)")
    s = W / vb[2]
    l, t, r_, b = bbox
    nvb = [vb[0] + l / s, vb[1] + t / s, (r_ - l) / s, (b - t) / s]
    root.set("viewBox", " ".join(f"{v:.2f}" for v in nvb))
    root.set("width", f"{nvb[2]:.0f}")
    root.set("height", f"{nvb[3]:.0f}")
    return nvb


def tallest_text_band(svg_path, tool):
    """Height (fraction of the rendered height) of the tallest run of inked rows."""
    _, (W, H), a = alpha_bbox(svg_path, tool, 1600)
    px = a.load()
    rows = [any(px[x, y] > 40 for x in range(0, W, 2)) for y in range(H)]
    best = cur = 0
    for on in rows:
        cur = cur + 1 if on else 0
        best = max(best, cur)
    return best / H


# ------------------------------------------------------------ main
def parse_map(s):
    out = {}
    for pair in (s or "").split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[norm_hex(k)] = v.strip()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path")
    ap.add_argument("--master", required=True, help="master logo (.svg preferred; .png/.jpg traced)")
    ap.add_argument("--name", help="file prefix (default: slug of meta.brand)")
    ap.add_argument("--out", default="logo", help="output dir relative to the JSON (default logo/)")
    ap.add_argument("--icon-fill", help="comma list of master fill hexes that make up the icon/mark")
    ap.add_argument("--icon-ids", help="comma list of element ids that make up the icon/mark")
    ap.add_argument("--reversed-map", help="override: '#master=#target,...' (refs allowed: #254acb={brand.primary-light})")
    a = ap.parse_args()

    jpath = os.path.abspath(a.json_path)
    jdir = os.path.dirname(jpath)
    data = bl.load(jpath)
    tool = find_rasteriser()
    try:
        import PIL  # noqa: F401
    except ImportError:
        die("Pillow required (pip install Pillow)")

    name = a.name or re.sub(r"[^a-z0-9]+", "-", data["meta"]["brand"].lower()).strip("-")
    outdir = os.path.join(jdir, a.out)
    for sub in ("source", "svg", "png", "pdf"):
        os.makedirs(os.path.join(outdir, sub), exist_ok=True)

    master = os.path.abspath(a.master)
    ext = os.path.splitext(master)[1].lower()
    origin = "client-vector"
    src_svg = os.path.join(outdir, "source", f"{name}-master.svg")
    if ext == ".svg":
        if os.path.abspath(master) != os.path.abspath(src_svg):
            shutil.copyfile(master, src_svg)
    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        origin = trace(master, src_svg)
        print(f"traced {master} -> {src_svg} ({origin})")
    else:
        die(f"unsupported master type {ext}")

    root = load_svg(src_svg)
    fills = master_fills(root)
    if not fills:
        die("no fills found in master")
    print("master fills: " + ", ".join(fills))

    roles = data["color"]["roles"]["light"]
    inv_bg = bl.color_of(data, roles["bg"]["inverse"])
    on_inv_ref = roles["text"]["on-inverse"]
    ink_ref = "{brand.ink}"
    light_ref = "{brand.primary-light}" if "primary-light" in data["color"]["brand"] else on_inv_ref

    variants = data["logo"].setdefault("variants", {})

    def explicit(vname):
        v = variants.get(vname, {})
        fm = v.get("fill_map") if isinstance(v, dict) else None
        return {norm_hex(k): val for k, val in fm.items()} if fm and all(norm_hex(k) in fills for k in fm) else None

    rev = explicit("reversed") or {}
    rev.update(parse_map(a.reversed_map))
    for f in fills:
        if f in rev:
            continue
        if bl.contrast(f, inv_bg) >= 3:
            rev[f] = f.upper()
        elif bl.luminance(bl.parse_color(f)) < 0.18 and bl.contrast(bl.color_of(data, on_inv_ref), inv_bg) >= 3:
            rev[f] = on_inv_ref if bl.luminance(bl.parse_color(f)) < 0.05 else light_ref
        else:
            rev[f] = light_ref if bl.contrast(bl.color_of(data, light_ref), inv_bg) >= 3 else on_inv_ref
    ident = {f: f.upper() for f in fills}
    maps = {
        "primary": explicit("primary") or ident,
        "reversed": rev,
        "mono-dark": explicit("mono-dark") or {f: ink_ref for f in fills},
        "mono-light": explicit("mono-light") or {f: on_inv_ref for f in fills},
    }

    # icon / wordmark split
    icon_fills = {norm_hex(x) for x in (a.icon_fill or "").split(",") if norm_hex(x)}
    icon_ids = {x.strip() for x in (a.icon_ids or "").split(",") if x.strip()}
    split = bool(icon_fills or icon_ids)
    if icon_fills - set(fills):
        die(f"--icon-fill {sorted(icon_fills - set(fills))} not among master fills {fills}")

    def is_icon(el, fill):
        return (el.get("id") in icon_ids) or (norm_hex(fill) in icon_fills)

    builds = {k: (root, m, "lockup") for k, m in maps.items()}
    if split:
        icon_root = keep_only(root, is_icon)
        word_root = keep_only(root, lambda el, f: not is_icon(el, f))
        icon_master = [f for f in fills if f in icon_fills] or fills
        word_master = [f for f in fills if f not in icon_fills] or fills
        builds["icon"] = (icon_root, explicit("icon") or {f: maps["primary"][f] for f in icon_master}, "icon")
        builds["icon-reversed"] = (icon_root, explicit("icon-reversed") or {f: rev[f] for f in icon_master}, "icon")
        builds["icon-mono-light"] = (icon_root, explicit("icon-mono-light") or {f: on_inv_ref for f in icon_master}, "icon")
        builds["wordmark"] = (word_root, explicit("wordmark") or {f: maps["primary"][f] for f in word_master}, "wordmark")
    else:
        msg = "no --icon-fill/--icon-ids: icon and wordmark marked not_applicable. Re-run with one to split the mark."
        print("WARN " + msg)
        for v in ("icon", "wordmark"):
            variants[v] = {"not_applicable": "Not split yet: " + msg}

    rel = lambda p: os.path.relpath(p, jdir)  # noqa: E731
    results = {}
    for vname, (vroot, fmap, kind) in builds.items():
        hexmap = {k: bl.color_of(data, v) for k, v in fmap.items()}
        vr = recolour(vroot, hexmap)
        crop_to_content(vr, tool)
        svg_p = os.path.join(outdir, "svg", f"{name}-{vname}.svg")
        write_svg(vr, svg_p)
        vb = [float(x) for x in vr.get("viewBox").split()]
        base = PNG_WIDTHS["icon" if kind == "icon" else "lockup"]
        pngs = {}
        for mult in (1, 2, 4):
            p = os.path.join(outdir, "png", f"{name}-{vname}@{mult}x.png")
            rasterise(svg_p, p, base * mult, tool)
            pngs[f"{mult}x"] = rel(p)
        pdf_p = os.path.join(outdir, "pdf", f"{name}-{vname}-cmyk.pdf")
        has_pdf = cmyk_pdf(svg_p, pdf_p, tool)
        results[vname] = {"svg": svg_p, "vb": vb, "kind": kind}
        prev = variants.get(vname) if isinstance(variants.get(vname), dict) else {}
        ms = MIN_SIZE["icon" if kind == "icon" else ("wordmark" if kind == "wordmark" else "lockup")]
        entry = {
            "use": prev.get("use") or {"icon-reversed": "Icon on dark grounds.",
                                       "icon-mono-light": "One-colour light icon on the primary colour or dark photography."
                                       }.get(vname, f"{vname} logo"),
            "colorway": {"primary": "full-colour", "icon": "full-colour", "wordmark": "full-colour",
                         "reversed": "reversed", "icon-reversed": "reversed", "icon-mono-light": "mono-light",
                         "mono-dark": "mono-dark", "mono-light": "mono-light"}[vname],
            "fill_map": {k: v for k, v in fmap.items()},
            "files": {"svg": rel(svg_p), "png": pngs, "pdf_cmyk": rel(pdf_p)},
            "aspect_ratio": round(vb[2] / vb[3], 3),
            "clear_space": prev.get("clear_space") or {},
            "min_size": prev.get("min_size") or {"px_width": ms[0], "mm_width": ms[1]},
        }
        if not has_pdf:
            entry["files"]["pdf_cmyk_missing"] = True
        variants[vname] = entry
        print(f"  {vname:14} {vb[2]:.0f}x{vb[3]:.0f}  ratio {entry['aspect_ratio']}  -> {rel(svg_p)}")

    # clear space: x measured from the wordmark's tallest text line
    lock_h = results["primary"]["vb"][3]
    if split and "wordmark" in results:
        wm_h = results["wordmark"]["vb"][3]
        x_abs = tallest_text_band(results["wordmark"]["svg"], tool) * wm_h
        basis = "x = " + data["logo"]["measure"]["definition"] + " (measured from the wordmark's tallest text line)"
    else:
        x_abs = 0.1 * lock_h
        basis = "x = 10% of lockup height (default; wordmark not split, confirm by eye)"
    for vname, r in results.items():
        e = variants[vname]
        if e["clear_space"].get("fraction_of_height") and e["clear_space"].get("basis", "").startswith("manual"):
            continue
        h = r["vb"][3]
        if r["kind"] == "icon":
            frac, b = 0.25, "quarter of icon height on every side"
        else:
            frac, b = x_abs / h, basis
        e["clear_space"] = {"x_multiple": 1, "fraction_of_height": round(min(frac, 1), 4), "basis": b}

    lm = data["logo"]
    lm["master"] = {"file": rel(src_svg), "origin": origin, "source_fills": fills}
    if split:
        lm["selection"]["icon_preference"] = ["icon", "icon-reversed", "icon-mono-light"]
    bl.save(jpath, data)
    print(f"\nRegistered {len(results)} variants in {jpath}. Next: python3 scripts/contrast.py {a.json_path}")


if __name__ == "__main__":
    main()
