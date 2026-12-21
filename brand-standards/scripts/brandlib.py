#!/usr/bin/env python3
"""Shared helpers for the brand-standards scripts.

Token references, colour maths (WCAG contrast, OKLCH, CMYK approximation),
JSON load/save. Standard library only; Pillow is used for ICC CMYK when present.

Reference syntax: "{path.to.token}" anywhere inside a string value.
  {brand.x} {neutral.x} {semantic.x} {dataviz.x}  -> color.<group>.x
  {roles.light.text.body}                         -> color.roles.light.text.body
  anything else resolves from the JSON root        -> {elevation.md}, {border.hairline}
A reference to a colour object resolves to its "hex"; to an object with
"value" resolves to that value. References may chain; cycles are errors.
"""
import glob
import json
import math
import os
import re

SCHEMA_VERSION = "2.1.0"
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLED_SCHEMA = os.path.join(SKILL_DIR, "references", "brand-standards.schema.json")

REF_RE = re.compile(r"\{([a-zA-Z][a-zA-Z0-9_\-]*(?:\.[a-zA-Z0-9_\-]+)+)\}")
PLACEHOLDER_RE = re.compile(r"\{\{[^}]*\}\}")
COLOR_GROUPS = ("brand", "neutral", "semantic", "dataviz")
ALIASES = {g: ("color", g) for g in COLOR_GROUPS}
ALIASES["roles"] = ("color", "roles")


class RefError(Exception):
    pass


# ---------------------------------------------------------------- io
def load(path):
    with open(path) as f:
        return json.load(f)


def dumps(data, indent=0, width=140):
    """Indented JSON; leaf objects/arrays that fit on one line stay on one line."""
    pad, pad2 = "  " * indent, "  " * (indent + 1)
    if isinstance(data, (dict, list)) and data:
        flat = json.dumps(data, ensure_ascii=False, separators=(", ", ": "))
        leaf = all(not isinstance(v, (dict, list)) for v in (data.values() if isinstance(data, dict) else data))
        if leaf and len(flat) + len(pad) <= width:
            return flat
        if isinstance(data, dict):
            items = [f"{pad2}{json.dumps(k, ensure_ascii=False)}: {dumps(v, indent + 1, width)}" for k, v in data.items()]
            return "{\n" + ",\n".join(items) + "\n" + pad + "}"
        items = [pad2 + dumps(v, indent + 1, width) for v in data]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"
    return json.dumps(data, ensure_ascii=False)


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(dumps(data) + "\n")
    os.replace(tmp, path)


# ---------------------------------------------------------------- refs
def _walk(data, parts):
    node = data
    for p in parts:
        if isinstance(node, dict) and p in node:
            node = node[p]
        elif isinstance(node, list) and p.isdigit() and int(p) < len(node):
            node = node[int(p)]
        else:
            return None, False
    return node, True


def lookup(data, path):
    """Return the raw node a dotted ref path points at (alias-aware)."""
    parts = path.split(".")
    if parts[0] in ALIASES:
        node, ok = _walk(data, list(ALIASES[parts[0]]) + parts[1:])
        if ok:
            return node, True
    return _walk(data, parts)


def resolve(data, value, _stack=()):
    """Resolve every {ref} inside a string. Non-strings pass through."""
    if not isinstance(value, str):
        return value

    def scalar(path):
        if path in _stack:
            raise RefError("reference cycle: " + " -> ".join(_stack + (path,)))
        node, ok = lookup(data, path)
        if not ok:
            raise RefError("unresolved reference {%s}" % path)
        if isinstance(node, dict):
            if "hex" in node:
                node = node["hex"]
            elif "value" in node:
                node = node["value"]
            else:
                raise RefError("{%s} points at an object, not a value" % path)
        if isinstance(node, (list, dict)):
            raise RefError("{%s} points at a list/object, not a value" % path)
        return str(resolve(data, node, _stack + (path,)))

    whole = REF_RE.fullmatch(value.strip())
    if whole:
        return scalar(whole.group(1))
    return REF_RE.sub(lambda m: scalar(m.group(1)), value)


def iter_strings(node, path=""):
    """Yield (json_path, string) for every string leaf."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from iter_strings(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from iter_strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def color_of(data, value):
    """Resolve a ref or literal to a normalised #RRGGBB / rgba string."""
    v = resolve(data, value).strip()
    return v


# ---------------------------------------------------------------- colour
HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?$")
RGBA_RE = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)$")


def parse_color(s):
    """-> (r, g, b, a) with r,g,b 0-255 ints and a 0-1. Raises ValueError."""
    s = s.strip()
    m = HEX_RE.match(s)
    if m:
        h = m.group(1)
        a = int(m.group(2), 16) / 255 if m.group(2) else 1.0
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a
    m = RGBA_RE.match(s)
    if m:
        a = float(m.group(4)) if m.group(4) is not None else 1.0
        return int(m.group(1)), int(m.group(2)), int(m.group(3)), a
    raise ValueError(f"unsupported colour '{s}' (use #RRGGBB, #RRGGBBAA or rgb()/rgba())")


def to_hex(rgb):
    return "#%02X%02X%02X" % tuple(int(round(c)) for c in rgb[:3])


def composite(fg, bg):
    """Alpha-composite fg (r,g,b,a) over opaque bg -> (r,g,b)."""
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = (_lin(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg):
    """WCAG 2.x contrast of two colour strings. Translucent fg composites over bg."""
    b = parse_color(bg)
    if b[3] < 1:
        raise ValueError(f"background '{bg}' must be opaque")
    f = parse_color(fg)
    frgb = composite(f, b) if f[3] < 1 else f[:3]
    l1, l2 = luminance(frgb), luminance(b[:3])
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def oklch(rgb):
    R, G, B = (_lin(c) for c in rgb[:3])
    l = 0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B
    m = 0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B
    s = 0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B
    l_, m_, s_ = (x ** (1 / 3) if x > 0 else 0 for x in (l, m, s))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.sqrt(a * a + bb * bb)
    H = (math.degrees(math.atan2(bb, a)) + 360) % 360
    return round(L * 100, 1), round(C, 3), round(H)


def oklch_str(rgb):
    L, C, H = oklch(rgb)
    return f"oklch({L}% {C} {H})"


def _icc_cmyk_profile():
    pats = [
        "/opt/homebrew/share/ghostscript/*/iccprofiles/default_cmyk.icc",
        "/usr/local/share/ghostscript/*/iccprofiles/default_cmyk.icc",
        "/usr/share/ghostscript/*/iccprofiles/default_cmyk.icc",
        "/usr/share/color/icc/ghostscript/default_cmyk.icc",
    ]
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    return None


_CMYK_XFORM = None


def cmyk_approx(rgb):
    """Approximate CMYK percentages for an sRGB colour.

    Uses Pillow ImageCms + Ghostscript's default_cmyk.icc when available
    (method 'icc'), otherwise the naive device formula (method 'naive').
    Always an approximation: specify real CMYK/Pantone from a printer proof.
    """
    global _CMYK_XFORM
    try:
        from PIL import Image, ImageCms
        prof = _icc_cmyk_profile()
        if prof:
            if _CMYK_XFORM is None:
                _CMYK_XFORM = ImageCms.buildTransform(
                    ImageCms.createProfile("sRGB"), ImageCms.getOpenProfile(prof),
                    "RGB", "CMYK", renderingIntent=1)  # relative colorimetric
            px = Image.new("RGB", (1, 1), tuple(int(c) for c in rgb[:3]))
            c, m, y, k = ImageCms.applyTransform(px, _CMYK_XFORM).getpixel((0, 0))
            return {"c": round(c / 2.55), "m": round(m / 2.55), "y": round(y / 2.55),
                    "k": round(k / 2.55)}, "icc:" + os.path.basename(prof)
    except Exception:
        pass
    r, g, b = (c / 255 for c in rgb[:3])
    k = 1 - max(r, g, b)
    if k >= 1:
        return {"c": 0, "m": 0, "y": 0, "k": 100}, "naive"
    c = (1 - r - k) / (1 - k)
    m = (1 - g - k) / (1 - k)
    y = (1 - b - k) / (1 - k)
    return {"c": round(c * 100), "m": round(m * 100), "y": round(y * 100),
            "k": round(k * 100)}, "naive"


# ---------------------------------------------------------------- schema
def find_schema(json_path, data):
    """Schema named by $schema (relative to the JSON), else the bundled one."""
    ref = data.get("$schema", "")
    if ref and not re.match(r"^[a-z]+://", ref):
        cand = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(json_path)), ref))
        if os.path.isfile(cand):
            return cand, None
        return BUNDLED_SCHEMA, f"$schema '{ref}' not found next to the JSON; using bundled schema"
    if ref:
        return BUNDLED_SCHEMA, f"$schema '{ref}' is a URL; using bundled schema"
    return BUNDLED_SCHEMA, "no $schema set; using bundled schema"


def palette(data):
    """Yield (group, name, entry) for every colour entry with a hex."""
    col = data.get("color", {})
    for g in COLOR_GROUPS:
        grp = col.get(g, {})
        if g == "dataviz":
            grp = grp.get("palette", {})
        for name, entry in grp.items():
            if isinstance(entry, dict) and "hex" in entry:
                yield g, name, entry


def role_items(data, mode):
    """Yield (kind, name, value) for roles of a mode; kind in bg/text/ui."""
    roles = data.get("color", {}).get("roles", {}).get(mode, {})
    for kind in ("bg", "text", "ui"):
        for name, val in roles.get(kind, {}).items():
            yield kind, name, val
