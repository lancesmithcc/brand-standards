#!/usr/bin/env python3
"""Render human/web artefacts from brand-standards.json (the JSON stays the only source).

  python3 render.py brand/brand-standards.json            # tokens.css + styleguide.html + brand-standards.md
  python3 render.py brand/brand-standards.json --landing  # also index.html skeleton (copy placeholders left)
  python3 render.py brand/brand-standards.json --only tokens

Outputs land next to the JSON. Refuses to render a brand that fails validate.py
unless --force (a styleguide of an invalid brand would mislead consumers).
"""
import argparse
import html
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402

E = html.escape
TPL = os.path.join(bl.SKILL_DIR, "templates")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


class Brand:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.dir = os.path.dirname(self.path)
        self.d = bl.load(self.path)

    def r(self, v):
        return bl.resolve(self.d, v)

    def role(self, mode, kind, name):
        return bl.color_of(self.d, self.d["color"]["roles"][mode][kind][name])

    def variant(self, name):
        v = self.d["logo"]["variants"].get(name, {})
        return None if "not_applicable" in v else v

    def logo_for(self, key, icon=False):
        sel = self.d["logo"]["selection"]
        # Mark-only logos have no icon split: fall back to the lockup selection.
        table = (sel.get("by_background_icon") or sel.get("by_background") or {}) if icon \
            else (sel.get("by_background") or {})
        name = table.get(key)
        v = self.variant(name) if name else None
        return (name, v["files"]["svg"]) if v else (None, None)


# ------------------------------------------------------------------ tokens.css
def tokens_css(b, indent="  "):
    d = b.d
    out = [":root{"]
    for g, n, e in bl.palette(d):
        out.append(f"{indent}--color-{n}:{e['hex']};")
    fams = d["typography"]["families"]
    for k, f in fams.items():
        out.append(f"{indent}--font-{k}:{f['stack']};")

    def roles(mode):
        return [f"{indent}--{kind}-{name}:{bl.color_of(d, v)};" for kind, name, v in bl.role_items(d, mode)]
    out += roles("light")
    for k, v in d["spacing"]["scale"].items():
        out.append(f"{indent}--space-{k}:{v};")
    for group, prefix in (("radius", "radius"), ("elevation", "shadow"), ("border", "border")):
        for k, v in d[group].items():
            if k != "note":
                out.append(f"{indent}--{prefix}-{k}:{b.r(v)};")
    ui = d["motion"]["ui"]
    for k, v in ui["easing"].items():
        out.append(f"{indent}--ease-{slug(k)}:{v};")
    for k, v in ui["duration"].items():
        out.append(f"{indent}--dur-{k}:{v};")
    for k, v in d["layout"]["web"]["containers"].items():
        out.append(f"{indent}--container-{k}:{v};")
    for k, s in d["typography"]["media"]["web"]["steps"].items():
        out.append(f"{indent}--type-{k}-size:{s['size']};--type-{k}-lh:{s['lh']};--type-{k}-weight:{s['weight']};"
                   f"--type-{k}-tracking:{s.get('tracking', '0')};--type-{k}-family:var(--font-{s['family']});")
    out.append("}")
    dark = "\n".join(roles("dark"))
    out.append("@media (prefers-color-scheme:dark){:root:not([data-theme=light]){\n" + dark + "\n}}")
    out.append(":root[data-theme=dark]{\n" + dark + "\n}")
    faces = []
    seen = set()
    for f in fams.values():
        for w, p in f.get("files", {}).items():
            if (f["name"], w) in seen or not os.path.isfile(os.path.join(b.dir, p)):
                continue
            seen.add((f["name"], w))
            fmt = {"ttf": "truetype", "otf": "opentype", "woff2": "woff2", "woff": "woff"}.get(p.rsplit(".", 1)[-1], "truetype")
            faces.append(f"@font-face{{font-family:'{f['name']}';src:url('{p}') format('{fmt}');font-weight:{w};font-display:swap}}")
    return "\n".join(faces + out)


def font_links(b):
    links = set()
    for f in b.d["typography"]["families"].values():
        has_local = any(os.path.isfile(os.path.join(b.dir, p)) for p in f.get("files", {}).values())
        if not has_local and f.get("google_css"):
            links.add(f["google_css"])
    if not links:
        return ""
    return ('<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            + "\n".join(f'<link href="{E(u)}" rel="stylesheet">' for u in sorted(links)))


# ------------------------------------------------------------------ sections
def img(src, alt, cls=""):
    return f'<img src="{E(src)}" alt="{E(alt)}"{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}>'


def sec_logo(b):
    d = b.d
    lg = d["logo"]
    sel = lg["selection"]
    assign = {}
    for key, v in sel.get("by_background", {}).items():
        assign.setdefault(v, []).append(key)
    for key, v in sel.get("by_background_icon", {}).items():
        assign.setdefault(v, []).append(key)
    pairs = d["accessibility"].get("logo_pairs", [])
    tiles = []
    for name, v in lg["variants"].items():
        if "not_applicable" in v:
            tiles.append(f'<div class="tile"><div class="ground" style="background:{b.role("light", "bg", "sunken")}">'
                         f'<p class="note">Not applicable</p></div><div class="meta"><b>{E(name)}</b><span>{E(v["not_applicable"])}</span></div></div>')
            continue
        keys = assign.get(name, [])
        label = "Chosen for"
        if not keys:
            ok = [p for p in pairs if p["variant"] == name and p["ok"]]
            keys = [f"{p['mode']}.{p['bg'][3:]}" for p in ok][:3]
            label = "Allowed on"
        ground_key = next((k for k in keys if k.startswith("light")), keys[0] if keys else "light.page")
        mode, bgname = ground_key.split(".", 1)
        ground = b.role(mode, "bg", bgname)
        is_icon = name.startswith("icon")
        f = v["files"]
        tiles.append(
            f'<div class="tile"><div class="ground{" icon" if is_icon else ""}" style="background:{ground}">'
            f'{img(f["svg"], d["meta"]["brand"] + " " + name + " logo")}</div>'
            f'<div class="meta"><b>{E(name)}</b><span>{E(v["use"])}</span>'
            f'<span>{label}: {E(", ".join(keys) or "none")}</span>'
            f'<span>Min {v["min_size"]["px_width"]}px · {v["min_size"]["mm_width"]}mm wide · clear space {v["clear_space"]["x_multiple"]}x</span>'
            f'<div class="files">{E(f["svg"])}<br>{E(f["png"]["1x"].rsplit("@", 1)[0])}@1x/2x/4x.png<br>{E(f.get("pdf_cmyk", ""))}</div></div></div>')
    # clear-space diagram for primary
    p = b.variant("primary")
    cs = ""
    if p:
        W = 300.0
        H = W / p["aspect_ratio"]
        x = p["clear_space"]["fraction_of_height"] * H * p["clear_space"]["x_multiple"]
        ink, line, link = b.role("light", "text", "default"), b.role("light", "ui", "border-strong"), b.role("light", "text", "link")
        tw, th = W + 2 * x, H + 2 * x
        cs = (f'<div class="cs"><div class="cs-fig"><svg viewBox="-10 -10 {tw + 20:.1f} {th + 20:.1f}" role="img" aria-label="Clear space diagram">'
              f'<rect x="0" y="0" width="{tw:.1f}" height="{th:.1f}" fill="none" stroke="{link}" stroke-dasharray="6 5" stroke-width="1.5"/>'
              f'<rect x="{x:.1f}" y="{x:.1f}" width="{W:.1f}" height="{H:.1f}" fill="none" stroke="{line}" stroke-width="1"/>'
              f'<image href="{E(p["files"]["svg"])}" x="{x:.1f}" y="{x:.1f}" width="{W:.1f}" height="{H:.1f}"/>'
              f'<line x1="{tw / 2:.1f}" y1="0" x2="{tw / 2:.1f}" y2="{x:.1f}" stroke="{link}" stroke-width="2"/>'
              f'<text x="{tw / 2 + 6:.1f}" y="{x / 2 + 5:.1f}" font-size="16" font-weight="700" fill="{ink}" style="font-family:var(--font-display)">x</text>'
              f'<line x1="0" y1="{th / 2:.1f}" x2="{x:.1f}" y2="{th / 2:.1f}" stroke="{link}" stroke-width="2"/>'
              f'<text x="{x / 2 - 4:.1f}" y="{th / 2 - 6:.1f}" font-size="16" font-weight="700" fill="{ink}" style="font-family:var(--font-display)">x</text>'
              f'</svg></div><div><h3 class="kicker" style="margin-top:0">Clear space and minimum size</h3>'
              f'<p>x = {E(lg["measure"]["definition"])} Keep {p["clear_space"]["x_multiple"]}x clear on every side: '
              f'<code>clear_px = {p["clear_space"]["fraction_of_height"]} × rendered height</code>.</p>'
              f'<div class="scroll" style="margin-top:1rem"><table class="data"><tr><th>Variant</th><th>Min px</th><th>Min mm</th><th>Clear</th></tr>'
              + "".join(f'<tr><td>{E(n)}</td><td class="num">{v["min_size"]["px_width"]}</td><td class="num">{v["min_size"]["mm_width"]}</td>'
                        f'<td class="num">{v["clear_space"]["fraction_of_height"]}h</td></tr>'
                        for n, v in lg["variants"].items() if "not_applicable" not in v)
              + '</table></div></div></div>')
    misuse = '<h3 class="kicker">Never</h3><ul class="rules no">' + "".join(f"<li>{E(m)}</li>" for m in lg["misuse"]) + "</ul>"
    rule = (f'<p class="note">Selection rule: walk <code>{E(", ".join(sel["preference"]))}</code>; take the first variant whose weakest fill '
            f'reaches {sel.get("min_ratio_colour", 4.5)}:1 (full-colour, reversed) or {sel["min_ratio"]}:1 (one-colour). '
            f'Photography: {E(sel["photo_rule"])}</p>')
    return f'<div class="kit">{"".join(tiles)}</div>{rule}{cs}{misuse}'


def swatch(name, e, big=False):
    cm = e.get("cmyk")
    approx = str(e.get("cmyk_source", "")).startswith("approx")
    cmyk = f'C{cm["c"]} M{cm["m"]} Y{cm["y"]} K{cm["k"]}{" approx." if approx else ""}' if cm else "CMYK not set"
    pms = f'<code>{E(e["pantone"])}</code>' if e.get("pantone") else ""
    return (f'<div class="sw{" big" if big else ""}"><div class="c" style="background:{e["hex"]}"></div><div class="m"><b>{E(name)}</b>'
            f'<code>{e["hex"]} · {E(e.get("oklch", ""))}</code><code>{E(cmyk)}</code>{pms}<em>{E(e["role"])}</em></div></div>')


def sec_color(b):
    d = b.d
    c = d["color"]
    parts = ['<h3 class="kicker" style="margin-top:0">Brand</h3><div class="swatches">'
             + "".join(swatch(n, e, True) for n, e in c["brand"].items()) + "</div>"]
    parts.append('<h3 class="kicker">Neutrals</h3><div class="swatches">' + "".join(swatch(n, e) for n, e in c["neutral"].items()) + "</div>")
    parts.append('<h3 class="kicker">Semantic</h3><div class="swatches">' + "".join(swatch(n, e) for n, e in c["semantic"].items()) + "</div>")
    dv = c["dataviz"]
    cats = [bl.color_of(d, x) for x in dv["categorical"]]
    on = b.role("light", "text", "on-primary")
    parts.append('<h3 class="kicker">Data visualisation</h3><p class="note" style="margin-top:0">Categorical, in order</p><div class="viz">'
                 + "".join(f'<div style="background:{h};color:{on}">{i + 1}</div>' for i, h in enumerate(cats)) + "</div>"
                 + '<p class="note">Sequential</p><div class="ramp">' + "".join(f'<div style="background:{bl.color_of(d, x)}"></div>' for x in dv["sequential"])
                 + '</div><p class="note">Diverging</p><div class="ramp">' + "".join(f'<div style="background:{bl.color_of(d, x)}"></div>' for x in dv["diverging"])
                 + '</div><ul class="rules" style="margin-top:1rem">' + "".join(f"<li>{E(r)}</li>" for r in dv["rules"]) + "</ul>")
    modes = []
    for mode in ("light", "dark"):
        R = lambda k, n: b.role(mode, k, n)  # noqa: E731
        modes.append(f'<div class="mode" style="background:{R("bg", "page")};border-color:{R("ui", "border")}">'
                     f'<p class="eyebrow" style="color:{R("text", "link")}">{mode} mode</p>'
                     f'<h3 style="color:{R("text", "default")}">Headline in text.default</h3>'
                     f'<p style="color:{R("text", "body")}">Body copy in text.body on bg.page. <a style="color:{R("text", "link")}" href="#colour">A link</a>.</p>'
                     f'<p style="color:{R("text", "muted")};font-size:.875rem">Muted metadata in text.muted</p>'
                     f'<span class="btnx" style="background:{R("bg", "primary")};color:{R("text", "on-primary")}">Primary action</span></div>')
    parts.append('<h3 class="kicker">Roles in both modes</h3><p class="note" style="margin-top:0">Consumers use roles '
                 '(<code>color.roles.&lt;mode&gt;.bg|text|ui.*</code>), not raw palette names.</p><div class="modes">' + "".join(modes) + "</div>")
    return "".join(parts)


def chip(p):
    """Text roles get an 'Aa' sample at the size the requirement assumes (large text when
    the pair only needs 3:1); ui roles are graphics, so they get a ring, not text."""
    if p["fg"].startswith("ui."):
        return (f'<span class="chip" role="img" aria-label="{E(p["fg"])} on {E(p["bg"])}" style="background:{p["bg_hex"]}">'
                f'<span style="display:block;width:1.25rem;height:1.25rem;border-radius:50%;border:3px solid {p["fg_hex"]}"></span></span>')
    big = (p.get("required_min") or 4.5) < 4.5
    return f'<span class="chip{" big" if big else ""}" style="background:{p["bg_hex"]};color:{p["fg_hex"]}">Aa</span>'


def sec_contrast(b):
    d = b.d
    acc = d["accessibility"]
    req = [p for p in acc["contrast_pairs"] if p.get("required_min") is not None]
    rows = "".join(
        f'<tr><td>{p["mode"]}</td><td><code>{E(p["fg"])}</code></td><td><code>{E(p["bg"])}</code></td>'
        f'<td>{chip(p)}</td>'
        f'<td class="num">{p["ratio"]:.2f}:1</td><td class="num">{p["required_min"]}:1</td>'
        f'<td>{"<span class=pass>PASS</span>" if p["pass"] else "<span class=fail>FAIL</span>"}</td></tr>' for p in req)
    t1 = ('<div class="scroll"><table class="data"><tr><th>Mode</th><th>Foreground</th><th>Background</th><th>Sample</th>'
          '<th>Ratio</th><th>Needs</th><th>Result</th></tr>' + rows + "</table></div>")
    sel = d["logo"]["selection"]
    lp = {(p["mode"] + "." + p["bg"][3:], p["variant"]): p for p in acc.get("logo_pairs", [])}
    lrows = ""
    for key, var in sel.get("by_background", {}).items():
        mode, bg = key.split(".", 1)
        p = lp.get((key, var))
        icon = sel.get("by_background_icon", {}).get(key, "")
        lrows += (f'<tr><td><code>{E(key)}</code></td><td><span class="chip" style="background:{b.role(mode, "bg", bg)}"></span></td>'
                  f'<td>{E(var)}</td><td>{E(icon)}</td><td class="num">{(str(p["ratio"]) + ":1") if p else "plate"}</td></tr>')
    t2 = ('<h3 class="kicker">Logo variant per background</h3><div class="scroll"><table class="data"><tr><th>Ground</th><th></th>'
          '<th>Lockup</th><th>Icon</th><th>Weakest fill</th></tr>' + lrows + "</table></div>")
    comp = acc.get("computed", {})
    note = (f'<p class="note">Full matrix: {comp.get("pairs", len(acc["contrast_pairs"]))} role pairs, {len(acc.get("logo_pairs", []))} logo pairs, '
            f'{len(acc.get("dataviz_pairs", []))} data-viz pairs in the JSON. Computed {E(comp.get("at", ""))}.</p>')
    return t1 + t2 + note


def sample_text(b, step):
    d = b.d
    if step in ("display", "title", "h1"):
        return d["meta"]["brand"]
    if step in ("eyebrow",):
        return d["meta"].get("tagline") or d["meta"]["industry"]
    if step.startswith("body") or step in ("caption", "small", "subtitle", "footnote", "lower-third-role"):
        return d["voice"]["channels"]["web"]["sample"]
    if step == "data":
        return "0123456789 · $79 · 21:30"
    if step == "lower-third-name":
        return sample(b, "person_name")
    return d["voice"]["channels"]["print"]["sample"]


def css_step(b, s, px=None, unit=None):
    fam = f"var(--font-{s['family']})"
    size = f"{px:.1f}px" if px is not None else s["size"]
    st = f"font-family:{fam};font-size:{size};line-height:{s['lh']};font-weight:{s['weight']};"
    if s.get("tracking"):
        st += f"letter-spacing:{s['tracking']};"
    if s.get("transform"):
        st += f"text-transform:{s['transform']};"
    return st


def sec_type(b):
    d = b.d
    t = d["typography"]
    fam_html = []
    for k, f in t["families"].items():
        files = ", ".join(f"{w}: {p}" for w, p in f.get("files", {}).items()) or "no local files"
        fam_html.append(f'<div><p class="eyebrow">{E(k)}</p><div class="glyph" style="font-family:var(--font-{k});font-weight:{max(f["weights"].values())}">Aa Rg 79</div>'
                        f'<b>{E(f["name"])}</b> · weights {E(", ".join(str(w) for w in f["weights"].values()))}'
                        f'<small>{E(f["role"])}</small><small>{E(f["source"])} · {E(f["licence"]["name"])}</small>'
                        f'<small class="mono">{E(files)}</small></div>')
    web = t["media"]["web"]
    steps = "".join(f'<div class="step"><div class="lbl">{E(n)}<br>{E(s["size"])}<br>{s["weight"]} / {s["lh"]}</div>'
                    f'<div class="spec" style="{css_step(b, s)}">{E(sample_text(b, n))}</div></div>' for n, s in web["steps"].items())
    media = []
    R = lambda m, k, n: b.role(m, k, n)  # noqa: E731

    def table(m):
        sc = t["media"][m]
        return ('<table>' + "".join(f'<tr><td>{E(n)}</td><td class="num">{s["size"]}{sc["unit"]} · {s["weight"]}</td></tr>'
                                    for n, s in sc["steps"].items())
                + f'<tr><td><b>Minimum</b></td><td class="num">{sc["min_size"]}{sc["unit"]}'
                + (f' · body {sc["min_body"]}' if sc.get("min_body") else "") + '</td></tr></table>')

    def cq(v, canvas_w):  # canvas units -> container-query width units, true to scale at any size
        return f"{v / canvas_w * 100:.3f}cqw"

    def stage(cw_, ch_, bg, pad, inner, border=""):
        return (f'<div class="stage" style="container-type:inline-size;width:100%;aspect-ratio:{cw_}/{ch_};background:{bg};{border}">'
                f'<div style="position:absolute;inset:0;padding:{cq(pad, cw_)};display:flex;flex-direction:column;gap:{cq(pad / 3, cw_)}">{inner}</div></div>')

    def line(step, cw_, color, text, k=1.0, extra=""):
        st = re.sub(r"font-size:[^;]+;", f"font-size:{cq(step['size'] * k, cw_)};", css_step(b, step))
        return f'<div style="{st}color:{color};{extra}">{E(text)}</div>'

    def pick(steps, *names):
        for n in names:
            if n in steps:
                return steps[n]
        return next(iter(steps.values()))

    # print: business card, canvas in mm, pt -> mm
    pf = d["layout"]["print"]["formats"]
    card = pf.get("business_card") or next(iter(pf.values()))
    tw, th = card["trim_mm"]
    ps = t["media"]["print"]["steps"]
    PT = 0.3528
    _, logo_src = b.logo_for("light.surface")
    safe = d["layout"]["print"]["safe_margin_mm"]
    inner = (line(pick(ps, "h3", "h2"), tw, R("light", "text", "default"), sample(b, "person_name"), PT)
             + line(pick(ps, "small", "body"), tw, R("light", "text", "body"), sample(b, "person_role"), PT)
             + (f'<img src="{E(logo_src)}" alt="" style="position:absolute;right:{cq(safe, tw)};bottom:{cq(safe, tw)};height:42%;width:auto">' if logo_src else ""))
    media.append(f'<div class="medium"><h4>Print · pt</h4>{stage(tw, th, R("light", "bg", "surface"), safe, inner, "border:1px solid " + R("light", "ui", "border"))}'
                 f'<p class="note" style="margin:0">Business card {tw}×{th}mm, type in true proportion, {safe}mm safe margin.</p>{table("print")}</div>')
    # social
    ss = t["media"]["social"]
    sw_, sh_ = ss.get("canvas_px", [1080, 1080])
    st = ss["steps"]
    _, icon_src = b.logo_for("light.primary", icon=True)
    safe_s = d["layout"]["social"]["formats"].get("square", {}).get("safe_px", {}).get("left", 64)
    inner = (line(pick(st, "eyebrow", "caption"), sw_, R("light", "text", "on-primary"), d["meta"].get("tagline") or d["meta"]["industry"])
             + line(pick(st, "display", "h1"), sw_, R("light", "text", "on-primary"), d["meta"]["brand"].split()[0], extra="margin-top:auto")
             + line(pick(st, "body"), sw_, R("light", "text", "on-primary"), d["voice"]["channels"]["social"]["sample"])
             + (f'<img src="{E(icon_src)}" alt="" style="height:{cq(110, sw_)};width:auto;align-self:flex-start">' if icon_src else ""))
    media.append(f'<div class="medium"><h4>Social · px at {sw_}×{sh_}</h4>{stage(sw_, sh_, R("light", "bg", "primary"), safe_s, inner)}{table("social")}</div>')
    # video
    vc = d["layout"]["video"]["canvas_px"]
    vst = t["media"]["video"]["steps"]
    lt = d["layout"]["video"]["lower_third"]
    plate = b.r(lt.get("plate", "{brand.ink}"))
    ts = (100 - d["layout"]["video"]["title_safe_pct"]) / 2
    nm, rl = pick(vst, "lower-third-name"), pick(vst, "lower-third-role")
    inner = (f'<div style="position:absolute;inset:{ts:.1f}%;border:1px dashed {R("dark", "ui", "border-strong")}"></div>'
             f'<div style="position:absolute;left:{lt["x_px"] / vc[0] * 100:.2f}%;top:{lt["y_px"] / vc[1] * 100:.2f}%;background:{plate};padding:{cq(16, vc[0])} {cq(28, vc[0])}">'
             + line(nm, vc[0], R("dark", "text", "default"), sample(b, "person_name"))
             + line(rl, vc[0], R("dark", "text", "body"), sample(b, "person_role")) + "</div>")
    media.append(f'<div class="medium"><h4>Video · px at {vc[0]}×{vc[1]}</h4>'
                 f'{stage(vc[0], vc[1], "linear-gradient(160deg," + R("dark", "bg", "surface") + "," + R("dark", "bg", "page") + ")", 0, inner)}'
                 f'<p class="note" style="margin:0">Lower third inside title-safe ({d["layout"]["video"]["title_safe_pct"]}%, dashed).</p>{table("video")}</div>')
    # slides
    sc_ = d["layout"]["slides"]
    sw2, sh2 = sc_["canvas_px"]
    sst = t["media"]["slides"]["steps"]
    _, slogo = b.logo_for("light.page", icon=True)
    inner = (line(pick(sst, "eyebrow", "footnote"), sw2, R("light", "text", "link"), d["meta"]["industry"])
             + line(pick(sst, "title", "heading"), sw2, R("light", "text", "default"), d["meta"].get("tagline") or d["meta"]["brand"])
             + line(pick(sst, "body"), sw2, R("light", "text", "body"), d["voice"]["channels"]["web"]["sample"])
             + (f'<img src="{E(slogo)}" alt="" style="position:absolute;right:{cq(sc_["margin_px"], sw2)};bottom:{cq(sc_["margin_px"], sw2)};height:{cq(72, sw2)};width:auto">' if slogo else ""))
    media.append(f'<div class="medium"><h4>Slides · px at {sw2}×{sh2}</h4>{stage(sw2, sh2, R("light", "bg", "page"), sc_["margin_px"], inner, "border:1px solid " + R("light", "ui", "border"))}{table("slides")}</div>')
    return (f'<div class="fam">{"".join(fam_html)}</div><h3 class="kicker">Web scale · rem, ratio {web["ratio"]}, base {E(web["base"])}, min {E(web["min_size"])}</h3>'
            f'{steps}<h3 class="kicker">Per medium</h3><p class="note" style="margin-top:0">Shown scaled; the tables give the real sizes consumers must use.</p><div class="media">{"".join(media)}</div>')


def frame_svg(w, h, safe, colors, extra="", label=""):
    """Canvas w×h with safe insets {top,right,bottom,left}; shaded no-go bands."""
    page, band, line, ink = colors
    s = 240 / max(w, h)
    W, H = w * s, h * s
    t, r, bt, l = (safe[k] * s for k in ("top", "right", "bottom", "left"))
    return (f'<svg viewBox="-2 -2 {W + 4:.1f} {H + 4:.1f}" role="img" aria-label="{E(label)}">'
            f'<rect x="0" y="0" width="{W:.1f}" height="{H:.1f}" fill="{page}" stroke="{line}" stroke-dasharray="4 3"/>'
            f'<path d="M0 0H{W:.1f}V{H:.1f}H0Z M{l:.1f} {t:.1f}V{H - bt:.1f}H{W - r:.1f}V{t:.1f}Z" fill="{band}" fill-rule="evenodd"/>'
            f'<rect x="{l:.1f}" y="{t:.1f}" width="{W - l - r:.1f}" height="{H - t - bt:.1f}" fill="none" stroke="{ink}" stroke-width="1.2"/>'
            + extra.replace("{s}", str(s)) + "</svg>")


def sec_layout(b):
    d = b.d
    L = d["layout"]
    page = b.role("light", "bg", "surface")
    band = b.role("light", "bg", "sunken")
    line = b.role("light", "ui", "border-strong")
    ink = b.role("light", "text", "link")
    accent = b.role("light", "text", "accent")
    cols = (page, band, line, ink)
    z = []
    # print
    P = L["print"]
    for key, f in list(P["formats"].items())[:2]:
        tw, th = f["trim_mm"]
        bleed, safe = P["bleed_mm"], f.get("safe_margin_mm", P["safe_margin_mm"])
        W, H = tw + 2 * bleed, th + 2 * bleed
        s = 240 / max(W, H)
        svg = (f'<svg viewBox="-2 -2 {W * s + 4:.1f} {H * s + 4:.1f}" role="img" aria-label="{E(key)} print zones">'
               f'<rect x="0" y="0" width="{W * s:.1f}" height="{H * s:.1f}" fill="{accent}" opacity=".18"/>'
               f'<rect x="{bleed * s:.1f}" y="{bleed * s:.1f}" width="{tw * s:.1f}" height="{th * s:.1f}" fill="{page}" stroke="{line}" stroke-dasharray="4 3"/>'
               f'<rect x="{(bleed + safe) * s:.1f}" y="{(bleed + safe) * s:.1f}" width="{(tw - 2 * safe) * s:.1f}" height="{(th - 2 * safe) * s:.1f}" fill="none" stroke="{ink}" stroke-width="1.2"/></svg>')
        z.append(f'<div class="zone">{svg}<p><b>Print · {E(key.replace("_", " "))}</b><br>Trim {tw}×{th}mm · bleed {bleed}mm ({P["bleed_in"]}in, tinted) · safe {safe}mm (solid line). {E(P["color_mode"])}.</p></div>')
    # social
    for key, f in L["social"]["formats"].items():
        w, h = f["canvas_px"]
        z.append(f'<div class="zone">{frame_svg(w, h, f["safe_px"], cols, label=key)}<p><b>Social · {E(key)}</b><br>{w}×{h}px · safe '
                 f'{f["safe_px"]["top"]}/{f["safe_px"]["right"]}/{f["safe_px"]["bottom"]}/{f["safe_px"]["left"]} · {E(f.get("use", ""))}</p></div>')
    # video
    V = L["video"]
    w, h = V["canvas_px"]
    a = (100 - V["action_safe_pct"]) / 200
    t = (100 - V["title_safe_pct"]) / 200
    s = 240 / w
    lt = V["lower_third"]
    extra = (f'<rect x="{w * a * s:.1f}" y="{h * a * s:.1f}" width="{w * (1 - 2 * a) * s:.1f}" height="{h * (1 - 2 * a) * s:.1f}" fill="none" stroke="{line}" stroke-dasharray="3 3"/>'
             f'<rect x="{lt["x_px"] * s:.1f}" y="{lt["y_px"] * s:.1f}" width="{lt["max_width_px"] * s * 0.45:.1f}" height="{110 * s:.1f}" fill="{b.r(lt.get("plate", "{brand.ink}"))}"/>')
    z.append(f'<div class="zone">{frame_svg(w, h, {"top": h * t, "bottom": h * t, "left": w * t, "right": w * t}, cols, extra, "video safe areas")}'
             f'<p><b>Video</b><br>{w}×{h}px · action-safe {V["action_safe_pct"]}% (dashed) · title-safe {V["title_safe_pct"]}% (solid) · lower third at {lt["x_px"]},{lt["y_px"]}px.</p></div>')
    if V.get("vertical"):
        vw, vh = V["vertical"]["canvas_px"]
        z.append(f'<div class="zone">{frame_svg(vw, vh, V["vertical"]["safe_px"], cols, label="vertical video")}<p><b>Video · vertical</b><br>{vw}×{vh}px; keep captions and logos out of tinted bands.</p></div>')
    # slides
    S = L["slides"]
    w, h = S["canvas_px"]
    s = 240 / w
    m, g, n = S["margin_px"], S["gutter_px"], S["columns"]
    cw = (w - 2 * m - (n - 1) * g) / n
    colsvg = "".join(f'<rect x="{(m + i * (cw + g)) * s:.1f}" y="{m * s:.1f}" width="{cw * s:.1f}" height="{(h - 2 * m) * s:.1f}" fill="{ink}" opacity=".12"/>' for i in range(n))
    z.append(f'<div class="zone">{frame_svg(w, h, {"top": m, "right": m, "bottom": m, "left": m}, cols, colsvg, "slide grid")}'
             f'<p><b>Slides</b><br>{w}×{h}px · {n} columns · {g}px gutter · {m}px margin · {S.get("baseline_px", 8)}px baseline.</p></div>')
    web = L["web"]
    webp = (f'<h3 class="kicker">Web</h3><p>Containers {E(" · ".join(f"{k} {v}" for k, v in web["containers"].items()))}. '
            f'Breakpoints {E(" · ".join(f"{k} {v}" for k, v in web["breakpoints"].items()))}. '
            f'Grid {web["grid"].get("columns", 12)} columns, gutter {E(str(web["grid"].get("gutter", "")))}. {E(web.get("deploy", ""))}</p>')
    return f'<div class="zones">{"".join(z)}</div>{webp}<p class="note">{E(L["social"].get("logo_placement", ""))}</p>'


def sec_channels(b):
    ch = b.d["layout"].get("channels", {})
    rows = ""
    for plat, c in ch.items():
        if plat == "verified":
            continue
        pl = c["placements"]
        lim = " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in c["copy_limits"].items())
        first = True
        for pn, p in pl.items():
            sp = p.get("safe_px")
            safe = f'{sp["top"]}/{sp["right"]}/{sp["bottom"]}/{sp["left"]}' if sp else "n/a"
            rows += (f'<tr><td>{"<b>" + E(plat) + "</b><br><small>" + E(c["kind"]) + "</small>" if first else ""}</td><td style="white-space:nowrap">{E(pn)}</td>'
                     f'<td class="num">{p["canvas_px"][0]}×{p["canvas_px"][1]}</td><td class="num">{E(p["aspect"])}</td><td class="num">{safe}</td>'
                     f'<td>{E(lim) if first else ""}</td><td>{E(c["logo_variant"]) + " · type: " + E(c["type_scale"]) if first else ""}</td></tr>')
            first = False
    return ('<div class="scroll"><table class="data wide"><tr><th>Platform</th><th>Placement</th><th>Canvas px</th><th>Aspect</th>'
            '<th>Safe t/r/b/l</th><th>Copy limits (chars)</th><th>Logo · type</th></tr>' + rows + '</table></div>'
            '<p class="note">Full data incl. file limits and text-on-image rules: <code>layout.channels</code>; sources and caveats: references/channels.md.</p>')


INFO_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>'


SAMPLE_DEFAULTS = {
    "cta_primary": "Primary action", "cta_secondary": "Secondary action", "alert": "A short, specific notice.",
    "card_eyebrow": "Label", "card_title": "Card title", "card_body": "One or two sentences of supporting copy.",
    "person_name": "Alex Doe", "person_role": "Role title", "badges": ["New", "Info", "Event"],
    "table": [["Item one", "$10"], ["Item two", "$20"], ["Item three", "$30"]], "table_head": ["Item", "Price"],
}


def sample(b, key):
    return (b.d["voice"].get("samples") or {}).get(key, SAMPLE_DEFAULTS[key])


def sec_components(b):
    d = b.d
    br = d["components"]["button"]
    bd = sample(b, "badges")
    th = sample(b, "table_head")
    rows = "".join(f'<tr><td>{E(r[0])}</td><td class="num">{E(r[1])}</td></tr>' for r in sample(b, "table"))
    return (f'<div class="comp"><div><h3 class="lab">Buttons</h3><div style="display:flex;flex-wrap:wrap;gap:.75rem"><a class="btn btn-primary" href="#components">{E(sample(b, "cta_primary"))}</a>'
            f'<a class="btn btn-secondary" href="#components">{E(sample(b, "cta_secondary"))}</a></div><p class="note">{E(br["rule"])}</p></div>'
            f'<div><h3 class="lab">Input</h3><div class="field"><label for="em">Email</label><input id="em" type="email" placeholder="you@example.com"></div>'
            f'<p class="note">{E(d["components"]["input"]["rule"])}</p></div>'
            f'<div><h3 class="lab">Badges</h3>' + " ".join(f'<span class="badge{" alt" if i == len(bd) - 1 else ""}">{E(x)}</span>' for i, x in enumerate(bd))
            + f'<p class="note">{E(d["components"]["badge"]["rule"])}</p></div>'
            f'<div><h3 class="lab">Alert</h3><div class="alert" role="status">{INFO_SVG}<div>{E(sample(b, "alert"))}</div></div>'
            f'<p class="note">{E(d["components"]["alert"]["rule"])}</p></div>'
            f'<div><h3 class="lab">Card</h3><div class="card"><p class="eyebrow">{E(sample(b, "card_eyebrow"))}</p><h3 style="font-size:1.25rem;margin:.35rem 0">{E(sample(b, "card_title"))}</h3>'
            f'<p>{E(sample(b, "card_body"))}</p></div><p class="note">{E(d["components"]["card"]["rule"])}</p></div>'
            f'<div><h3 class="lab">Table</h3><div class="scroll"><table class="data"><tr><th>{E(th[0])}</th><th style="text-align:right">{E(th[1])}</th></tr>'
            f'{rows}</table></div><p class="note">{E(d["components"]["table"]["rule"])}</p></div></div>')


def sec_voice(b):
    v = b.d["voice"]
    return (f'<div class="cols"><div><h3 class="kicker" style="margin-top:0">Principles</h3><ul class="rules">{"".join(f"<li>{E(x)}</li>" for x in v["principles"])}</ul>'
            f'<h3 class="kicker">Do</h3><ul class="rules">{"".join(f"<li>{E(x)}</li>" for x in v["do"])}</ul></div>'
            f'<div><h3 class="kicker" style="margin-top:0">Don\'t</h3><ul class="rules no">{"".join(f"<li>{E(x)}</li>" for x in v["dont"])}</ul>'
            f'<h3 class="kicker">Banned words</h3><div class="banned">{"".join(f"<span>{E(x)}</span>" for x in v["banned_words"])}</div></div></div>'
            f'<h3 class="kicker">By channel</h3><div class="samples">'
            + "".join(f'<div><b>{E(k)} · max {c.get("max_words", "")} words</b><p>{E(c["sample"])}</p></div>' for k, c in v["channels"].items()) + "</div>")


def sec_motion(b):
    m = b.d["motion"]
    ui = m["ui"]
    la = m["logo_animation"]
    lt = m["lower_thirds"]
    cap = m["captions"]
    tr = m["transitions"]
    return (f'<div class="cols"><div><h3 class="kicker" style="margin-top:0">Interface</h3><p>'
            + " · ".join(f"<code>{E(k)}</code> {E(v)}" for k, v in {**ui["easing"], **ui["duration"]}.items())
            + f'</p><ul class="rules" style="margin-top:1rem">{"".join(f"<li>{E(x)}</li>" for x in ui.get("rules", []))}</ul></div>'
            f'<div><h3 class="kicker" style="margin-top:0">Logo animation · {la["duration_ms"]}ms · {E(la["variant"])}</h3><div class="timeline">'
            + "".join(f'<div><code>{E(s.split(":", 1)[0])}</code><span>{E(s.split(":", 1)[-1].strip())}</span></div>' for s in la["sequence"])
            + f'</div><ul class="rules" style="margin-top:1rem">{"".join(f"<li>{E(x)}</li>" for x in la.get("rules", []))}</ul></div></div>'
            f'<div class="cols" style="margin-top:2rem"><div><h3 class="kicker">Lower thirds</h3><p>In {lt["in_ms"]}ms · hold {lt["hold_ms"]}ms · out {lt["out_ms"]}ms. {E(lt.get("style", ""))}</p></div>'
            f'<div><h3 class="kicker">Captions</h3><p>{cap["max_chars_per_line"]} characters a line, {cap["max_lines"]} lines max, {E(b.r(str(cap.get("size", ""))))}px. {E(cap.get("position", ""))}.</p></div>'
            f'<div><h3 class="kicker">Transitions</h3><p>Default <b>{E(tr["default"])}</b>. Allowed: {E(", ".join(tr["allowed"]))}. Never: {E(", ".join(tr["banned"]))}.</p></div></div>'
            f'<p class="note">{E(m["reduced_motion"])}</p>')


ICONS = [
    '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
    '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    '<path d="m8 3 4 8 5-5 5 15H2L8 3z"/>',
]


def sec_imagery(b):
    d = b.d
    im = d["imagery"]
    ic = d["iconography"]
    col = b.r(ic["color"].get("default", "{brand.ink}"))
    icons = "".join(f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="{col}" stroke-width="{ic["stroke_px"]}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{p}</svg>'
                    for p, s in zip(ICONS, [24, 24, 32, 32, 48]))
    return (f'<h3 class="kicker" style="margin-top:0">Source precedence</h3><ol class="prio">'
            + "".join(f'<li><div><b>{E(s["source"])}</b> · {E(s["use_for"])} <span class="note">({E(s.get("tool", ""))})</span></div></li>' for s in im["source_priority"])
            + f'</ol><div class="cols" style="margin-top:2rem"><div><h3 class="kicker">Approved subjects</h3><ul class="rules">{"".join(f"<li>{E(x)}</li>" for x in im["approved_subjects"])}</ul></div>'
            f'<div><h3 class="kicker">Strictly prohibited</h3><ul class="rules no">{"".join(f"<li>{E(x)}</li>" for x in im["strictly_prohibited"])}</ul></div></div>'
            f'<h3 class="kicker">Appropriateness gate, every image</h3><ul class="rules">{"".join(f"<li>{E(x)}</li>" for x in im["checklist"])}</ul>'
            f'<h3 class="kicker">Icons · {E(ic["style"])}, {ic["stroke_px"]}px stroke, {ic["grid_px"]}px grid, min {ic["min_px"]}px · {E(ic["library"]["name"])} ({E(ic["library"]["licence"])})</h3>'
            f'<div style="display:flex;gap:1.5rem;align-items:flex-end;flex-wrap:wrap">{icons}</div>'
            f'<ul class="rules" style="margin-top:1rem">{"".join(f"<li>{E(x)}</li>" for x in ic.get("rules", []))}</ul>')


def styleguide(b):
    d = b.d
    with open(os.path.join(TPL, "styleguide.html")) as f:
        s = f.read()
    s = s.replace("<html lang=\"en\">", "<html lang=\"en\" data-theme=\"light\">")
    _, hdr = b.logo_for("light.inverse")
    logo_html = img(hdr, d["meta"]["brand"] + " logo", "logo") if hdr else ""
    rep = {
        "/*{{TOKENS_CSS}}*/": tokens_css(b),
        "{{FONT_LINKS}}": font_links(b),
        "{{HEADER_LOGO}}": logo_html,
        "{{FOOTER_LOGO}}": logo_html,
        "{{VERSION}}": E(d["meta"]["version"]),
        "{{SCHEMA_VERSION}}": E(d["schema_version"]),
        "{{UPDATED}}": E(d["meta"]["updated"]),
        "{{ATMOSPHERE}}": E(d["meta"]["atmosphere"]),
        "{{LOGO_LOCKUP}}": E(d["logo"]["lockup"]),
        "{{LOGO_KIT}}": sec_logo(b),
        "{{COLOR_STRATEGY}}": E(f'{d["color"]["strategy"]["name"].capitalize()}. {d["color"]["strategy"]["rationale"]} {d["color"]["strategy"].get("proportion", "")}'),
        "{{COLOR}}": sec_color(b),
        "{{CONTRAST_SUMMARY}}": E(f'{sum(1 for p in d["accessibility"]["contrast_pairs"] if p.get("pass"))} of '
                                  f'{sum(1 for p in d["accessibility"]["contrast_pairs"] if p.get("required_min") is not None)} required pairs pass.'),
        "{{CONTRAST}}": sec_contrast(b),
        "{{TYPE_RATIONALE}}": E(d["typography"].get("rationale", "")),
        "{{TYPE}}": sec_type(b),
        "{{LAYOUT}}": sec_layout(b),
        "{{CHANNELS_NOTE}}": E(d["layout"].get("channels", {}).get("verified", "")),
        "{{CHANNELS}}": sec_channels(b),
        "{{COMPONENTS}}": sec_components(b),
        "{{VOICE_TONE}}": E(d["voice"]["tone"]),
        "{{VOICE}}": sec_voice(b),
        "{{MOTION}}": sec_motion(b),
        "{{IMAGERY_PRINCIPLE}}": E(d["imagery"]["principle"]),
        "{{IMAGERY}}": sec_imagery(b),
        "{{BRAND_NAME}}": E(d["meta"]["brand"]),
    }
    for k, v in rep.items():
        s = s.replace(k, v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", s)
    if left:
        raise SystemExit(f"styleguide template markers not filled: {sorted(set(left))}")
    return s


# ------------------------------------------------------------------ markdown
def markdown(b):
    d = b.d
    m = d["meta"]
    c = d["color"]
    out = [f"# {m['brand']} brand standards", "",
           f"Version {m['version']} · updated {m['updated']} · schema {d['schema_version']}  ",
           "Generated from `brand-standards.json` by `scripts/render.py`. Edit the JSON, not this file.", "",
           "## 1. Brand at a glance", "", "| Field | Value |", "|---|---|",
           f"| Industry | {m['industry']} |", f"| Location | {m.get('location', '')} |", f"| Register | {m['register']} |",
           f"| Personality | {', '.join(m['personality'])} |", f"| Primary audience | {m['audience']['primary']} |",
           f"| Mindset | {m['audience']['mindset']} |", f"| Decision drivers | {'; '.join(m['audience']['decision_drivers'])} |", "",
           f"**Atmosphere.** {m['atmosphere']}", "",
           "## 2. Logo", "", d["logo"]["lockup"], "", f"Clear-space measure x: {d['logo']['measure']['definition']}", "",
           "| Variant | Use | Min px | Min mm | Clear space (fraction of height) | SVG |", "|---|---|---|---|---|---|"]
    for n, v in d["logo"]["variants"].items():
        if "not_applicable" in v:
            out.append(f"| {n} | n/a: {v['not_applicable']} | | | | |")
        else:
            out.append(f"| {n} | {v['use']} | {v['min_size']['px_width']} | {v['min_size']['mm_width']} | {v['clear_space']['fraction_of_height']} | `{v['files']['svg']}` |")
    sel = d["logo"]["selection"]
    out += ["", "**Variant per background** (computed by contrast.py):", ""]
    out += [f"- `{k}` → {v}" + (f" (icon: {sel.get('by_background_icon', {}).get(k)})" if sel.get("by_background_icon") else "") for k, v in sel.get("by_background", {}).items()]
    out += ["", f"Photography: {sel['photo_rule']}", "", "**Never:** " + "; ".join(d["logo"]["misuse"]) + ".", "",
            "## 3. Colour", "", f"**{c['strategy']['name']}.** {c['strategy']['rationale']} {c['strategy'].get('proportion', '')}", "",
            "| Group | Token | Hex | OKLCH | CMYK | Pantone | Role |", "|---|---|---|---|---|---|---|"]
    for g, n, e in bl.palette(d):
        cm = e.get("cmyk")
        cms = f"{cm['c']}/{cm['m']}/{cm['y']}/{cm['k']}" + (" (approx)" if str(e.get("cmyk_source", "")).startswith("approx") else "") if cm else ""
        out.append(f"| {g} | `{n}` | {e['hex']} | {e.get('oklch', '')} | {cms} | {e.get('pantone') or ''} | {e['role']} |")
    out += ["", "### Roles", "", "| Role | Light | Dark |", "|---|---|---|"]
    for kind, name, v in bl.role_items(d, "light"):
        dv = d["color"]["roles"]["dark"][kind].get(name, "")
        out.append(f"| `{kind}.{name}` | {v} = {bl.color_of(d, v)} | {dv} = {bl.color_of(d, dv) if dv else ''} |")
    out += ["", "### Contrast (computed)", "", "| Mode | Foreground | Background | Ratio | Needs | Result |", "|---|---|---|---|---|---|"]
    for p in d["accessibility"]["contrast_pairs"]:
        if p.get("required_min") is not None:
            out.append(f"| {p['mode']} | `{p['fg']}` | `{p['bg']}` | {p['ratio']}:1 | {p['required_min']}:1 | {'PASS' if p['pass'] else 'FAIL'} |")
    t = d["typography"]
    out += ["", "## 4. Typography", "", t.get("rationale", ""), "", "| Family | Name | Weights | Source | Licence | Files |", "|---|---|---|---|---|---|"]
    for k, f in t["families"].items():
        out.append(f"| {k} | {f['name']} | {', '.join(map(str, f['weights'].values()))} | {f['source']} | {f['licence']['name']} | {', '.join(f.get('files', {}).values()) or 'none'} |")
    for medium, sc in t["media"].items():
        unit = sc.get("unit")
        out += ["", f"### {medium} ({unit}" + (f", canvas {sc['canvas_px'][0]}×{sc['canvas_px'][1]}" if sc.get("canvas_px") else "") + f", min {sc['min_size']})", "",
                "| Step | Size | Line height | Weight | Family | Use |", "|---|---|---|---|---|---|"]
        for n, s in sc["steps"].items():
            out.append(f"| {n} | {s['size']} | {s['lh']} | {s['weight']} | {s['family']} | {s.get('use', '')} |")
    L = d["layout"]
    out += ["", "## 5. Layout and safe zones", "",
            f"- **Web:** containers {', '.join(f'{k} {v}' for k, v in L['web']['containers'].items())}; breakpoints {', '.join(f'{k} {v}' for k, v in L['web']['breakpoints'].items())}.",
            f"- **Print:** bleed {L['print']['bleed_mm']}mm / {L['print']['bleed_in']}in, safe margin {L['print']['safe_margin_mm']}mm, {L['print']['color_mode']}. Formats: "
            + ", ".join(f"{k} {v['trim_mm'][0]}×{v['trim_mm'][1]}mm" for k, v in L["print"]["formats"].items()) + ".",
            "- **Social:** " + "; ".join(f"{k} {v['canvas_px'][0]}×{v['canvas_px'][1]} safe {v['safe_px']['top']}/{v['safe_px']['right']}/{v['safe_px']['bottom']}/{v['safe_px']['left']}" for k, v in L["social"]["formats"].items()) + ".",
            f"- **Video:** {L['video']['canvas_px'][0]}×{L['video']['canvas_px'][1]}, action-safe {L['video']['action_safe_pct']}%, title-safe {L['video']['title_safe_pct']}%, lower third at {L['video']['lower_third']['x_px']},{L['video']['lower_third']['y_px']}.",
            f"- **Slides:** {L['slides']['canvas_px'][0]}×{L['slides']['canvas_px'][1]}, {L['slides']['columns']} columns, {L['slides']['gutter_px']}px gutter, {L['slides']['margin_px']}px margins.", ""]
    if L.get("channels"):
        out += ["### Channels", "", f"_{L['channels'].get('verified', '')}_", "", "| Platform | Placements | Copy limits | Logo | Type scale |", "|---|---|---|---|---|"]
        for p, cdef in L["channels"].items():
            if p == "verified":
                continue
            out.append(f"| {p} | {', '.join(f'{n} {v['canvas_px'][0]}×{v['canvas_px'][1]}' for n, v in cdef['placements'].items())} | "
                       f"{', '.join(f'{k} {v}' for k, v in cdef['copy_limits'].items())} | {cdef['logo_variant']} | {cdef['type_scale']} |")
    v = d["voice"]
    out += ["", "## 6. Voice", "", v["tone"], "", "**Principles:** " + " ".join(v["principles"]), "",
            "**Do:** " + "; ".join(v["do"]) + ".", "", "**Don't:** " + "; ".join(v["dont"]) + ".", "",
            "**Banned words:** " + ", ".join(v["banned_words"]) + ".", ""]
    if v.get("preferred_terms"):
        out += ["**Say / instead of:** " + "; ".join(f"{k} / {w}" for k, w in v["preferred_terms"].items()) + ".", ""]
    out += [f"- **{k}** (max {ch.get('max_words', '')} words): {ch['sample']}" for k, ch in v["channels"].items()]
    mo = d["motion"]
    out += ["", "## 7. Motion", "", f"UI: {', '.join(f'{k} {x}' for k, x in {**mo['ui']['easing'], **mo['ui']['duration']}.items())}.", "",
            f"Logo animation ({mo['logo_animation']['duration_ms']}ms): " + " · ".join(mo["logo_animation"]["sequence"]) + ".", "",
            f"Lower thirds: in {mo['lower_thirds']['in_ms']}ms, hold {mo['lower_thirds']['hold_ms']}ms, out {mo['lower_thirds']['out_ms']}ms.  ",
            f"Captions: {mo['captions']['max_chars_per_line']} chars/line, {mo['captions']['max_lines']} lines.  ",
            f"Transitions: default {mo['transitions']['default']}; allowed {', '.join(mo['transitions']['allowed'])}; never {', '.join(mo['transitions']['banned'])}.  ",
            f"Reduced motion: {mo['reduced_motion']}", ""]
    ic = d["iconography"]
    out += ["## 8. Iconography", "", f"{ic['style']} icons, {ic['stroke_px']}px stroke, {ic['grid_px']}px grid, sizes {ic['sizes_px']}, min {ic['min_px']}px. Library {ic['library']['name']} ({ic['library']['licence']}). " + " ".join(ic.get("rules", [])), ""]
    im = d["imagery"]
    out += ["## 9. Imagery (strict)", "", im["principle"], "", "**Source precedence**", ""]
    out += [f"{s['rank']}. **{s['source']}**: {s['use_for']} ({s.get('tool', '')})" for s in im["source_priority"]]
    out += ["", "**Approved subjects:** " + "; ".join(im["approved_subjects"]) + ".", "",
            "**Strictly prohibited:** " + "; ".join(im["strictly_prohibited"]) + ".", ""]
    if im.get("safety_and_suitability"):
        out += [f"**{k.replace('_', ' ').capitalize()}:** {x}" for k, x in im["safety_and_suitability"].items()] + [""]
    out += ["**Gate (every image):**", ""] + [f"- [ ] {x}" for x in im["checklist"]] + [""]
    out += ["## 10. Components", ""]
    for n, cdef in d["components"].items():
        rule = cdef.get("rule", "")
        props = {k: x for k, x in cdef.items() if k != "rule" and not isinstance(x, dict)}
        out.append(f"- **{n}**: {rule} " + ", ".join(f"{k} `{x}`" for k, x in props.items()))
        for vn, vv in ((k, x) for k, x in cdef.items() if isinstance(x, dict)):
            out.append(f"  - {vn}: " + ", ".join(f"{k} `{x}`" for k, x in vv.items()))
    a = d["accessibility"]
    out += ["", "## 11. Accessibility", "", f"{a['standard']}. Targets {a['min_target_px']}px. {a.get('focus', '')}. {a.get('semantics', '')}.", ""]
    return "\n".join(out) + "\n"


def md_page(b):
    with open(os.path.join(TPL, "brand-standards.md")) as f:
        t = f.read()
    t = re.sub(r"\A<!--.*?-->\n", "", t, flags=re.S)
    return t.replace("{{GENERATED}}", markdown(b)).replace("{{SCHEMA_VERSION}}", b.d["schema_version"])


# ------------------------------------------------------------------ landing
def landing(b):
    with open(os.path.join(TPL, "landing.html")) as f:
        s = f.read()
    _, light = b.logo_for("light.page")
    _, dark = b.logo_for("light.inverse")
    s = s.replace("/*{{TOKENS_CSS}}*/", tokens_css(b)).replace("{{FONT_LINKS}}", font_links(b))
    s = s.replace("{{LOGO_ON_LIGHT}}", light or "").replace("{{LOGO_ON_DARK}}", dark or "")
    s = s.replace("{{BRAND_NAME}}", E(b.d["meta"]["brand"]))
    s = s.replace("{{OVERLAY_HORIZONTAL}}", b.r(b.d["color"]["overlay"]["photo_horizontal"]))
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("json_path")
    ap.add_argument("--only", choices=["tokens", "styleguide", "md"])
    ap.add_argument("--landing", action="store_true")
    ap.add_argument("--force", action="store_true", help="render even if validate.py fails")
    a = ap.parse_args()
    if not a.force:
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "validate.py"), a.json_path, "--quiet"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout + r.stderr)
            print("render.py: brand does not validate; fix it (or --force for a draft).")
            return 1
    b = Brand(a.json_path)
    jobs = {"tokens": ("tokens.css", lambda: tokens_css(b) + "\n"),
            "styleguide": ("styleguide.html", lambda: styleguide(b)),
            "md": ("brand-standards.md", lambda: md_page(b))}
    for k, (fn, f) in jobs.items():
        if a.only and a.only != k:
            continue
        p = os.path.join(b.dir, fn)
        with open(p, "w") as fh:
            fh.write(f())
        print("wrote " + p)
        if k == "styleguide":  # QA-gate sidecar (media-hygiene references/sidecars.md)
            side = os.path.join(b.dir, "styleguide.asset.json")
            bl.save(side, {
                "medium": "web", "source": "owned",
                "waive": {
                    "brand-voice": "styleguide documents voice.banned_words; listing them is the point",
                    "stats-sources": "figures are token values, spec numbers and sample component copy, not claims",
                }})
            print("wrote " + side)
    if a.landing:
        p = os.path.join(b.dir, "index.html")
        if os.path.exists(p) and not a.force:
            print(f"skip {p}: exists (copy is hand-written; --force to overwrite)")
        else:
            with open(p, "w") as fh:
                fh.write(landing(b))
            print("wrote " + p + " (fill the {{COPY}} placeholders, then run lint-html.py)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
