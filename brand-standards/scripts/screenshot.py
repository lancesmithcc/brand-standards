#!/usr/bin/env python3
"""Full-page screenshots of a local HTML file at desktop and mobile widths.

  python3 screenshot.py brand/styleguide.html [--out brand/shots] [--widths 1440,390]

Uses, in order: Node `playwright` (if resolvable without installing), else headless
Google Chrome / Chromium (tall window, then the empty tail is trimmed with Pillow).
Fails clearly if neither exists. Never downloads anything.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

CHROMES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "", shutil.which("chromium-browser") or "",
]

NODE_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const [url, out, w] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: +w, height: 900 }, deviceScaleFactor: 1 });
  await p.goto(url, { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: out, fullPage: true });
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def node_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require.resolve('playwright')"], capture_output=True)
    return r.returncode == 0


def trim(png):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None  # our own full-page capture
    im = Image.open(png).convert("RGB")
    w, h = im.size
    px = im.load()
    last = [px[x, h - 1] for x in range(0, w, 7)]
    y = h - 1
    while y > 0 and [px[x, y] for x in range(0, w, 7)] == last:
        y -= 1
    im.crop((0, 0, w, min(h, y + 2))).save(png)
    return im.size[0], y + 2


CHROME_MIN_W = 500  # headless Chrome will not lay out narrower than this


def chrome_shot(chrome, url, out, width, height):
    with tempfile.TemporaryDirectory() as prof:
        target, win_w = url, width
        if width < CHROME_MIN_W:  # narrow viewport: render inside an iframe of the exact width
            wrapper = os.path.join(prof, "narrow.html")
            with open(wrapper, "w") as f:
                f.write(f'<!doctype html><html><body style="margin:0"><iframe src="{url}" '
                        f'style="display:block;border:0;width:{width}px;height:{height}px"></iframe></body></html>')
            target, win_w = "file://" + wrapper, CHROME_MIN_W
        cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
               "--allow-file-access-from-files", f"--user-data-dir={prof}", "--force-device-scale-factor=1",
               "--virtual-time-budget=6000", f"--window-size={win_w},{height}", f"--screenshot={out}", target]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not os.path.exists(out):
            raise SystemExit(f"chrome screenshot failed: {r.stderr[-400:]}")
        if win_w != width:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            Image.open(out).crop((0, 0, width, height)).save(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html")
    ap.add_argument("--out")
    ap.add_argument("--widths", default="1440,390")
    a = ap.parse_args()
    html = os.path.abspath(a.html)
    out = os.path.abspath(a.out or os.path.join(os.path.dirname(html), "shots"))
    os.makedirs(out, exist_ok=True)
    url = "file://" + html
    base = os.path.splitext(os.path.basename(html))[0]
    use_node = node_playwright()
    chrome = next((c for c in CHROMES if c and os.path.exists(c)), None)
    if not use_node and not chrome:
        print("ERROR: no headless browser. Install Google Chrome, or `npm i playwright` in this project.", file=sys.stderr)
        return 2
    for w in (int(x) for x in a.widths.split(",")):
        p = os.path.join(out, f"{base}-{w}.png")
        if use_node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
                f.write(NODE_JS)
            subprocess.run(["node", f.name, url, p, str(w)], check=True)
            os.unlink(f.name)
        else:  # grow the window until two sizes give the same trimmed height
            h, prev = 8000 if w >= 600 else 16000, None
            while True:
                chrome_shot(chrome, url, p, w, h)
                _, used = trim(p)
                if (prev is not None and abs(used - prev) <= 2) or h >= 64000:
                    break
                prev, h = used, h * 2
        print("wrote " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
