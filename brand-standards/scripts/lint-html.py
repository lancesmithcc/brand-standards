#!/usr/bin/env python3
"""Lint HTML for the design-law bans. Exit 1 on any hit.

  python3 lint-html.py index.html styleguide.html templates/*.html

Bans checked (references/design-laws.md):
  glass        backdrop-filter anywhere (glassmorphism)
  logo-filter  CSS filter on an <img> (inline or by a rule naming img/logo) -> use a variant file
  grad-text    background-clip:text (gradient text)
  pure         #fff/#ffffff/#000/#000000, white, black as CSS colour values
  side-stripe  border-left/right wider than 1px (side-stripe cards/alerts)
  two-primary  more than one .btn-primary before the end of the first <section>
  em-dash      em dash or double hyphen in visible text
  card-grid    3+ sibling elements with identical class lists that each contain an <svg> and a heading
"""
import re
import sys
from html.parser import HTMLParser


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)


def lint(path):
    src = open(path, encoding="utf-8").read()
    hits = []
    css = " ".join(re.findall(r"<style[^>]*>(.*?)</style>", src, re.S)) + " " + " ".join(re.findall(r'style="([^"]*)"', src))
    css_nocomment = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    def hit(rule, msg):
        hits.append(f"{path}: [{rule}] {msg}")

    if re.search(r"backdrop-filter\s*:", css_nocomment):
        hit("glass", "backdrop-filter used (glassmorphism banned; use a solid surface)")
    if re.search(r"<img[^>]*style=\"[^\"]*filter\s*:", src) or re.search(r"(img|logo)[^{]*\{[^}]*(?<!backdrop-)filter\s*:", css_nocomment):
        hit("logo-filter", "CSS filter on an image/logo (use the reversed/mono variant file)")
    if re.search(r"background-clip\s*:\s*text", css_nocomment):
        hit("grad-text", "background-clip:text (gradient text banned)")
    for m in re.finditer(r":\s*[^;{}]*?(#fff(?:fff)?|#000(?:000)?|\bwhite\b|\bblack\b)(?![0-9a-fA-F-])", css_nocomment, re.I):
        hit("pure", f"pure colour '{m.group(1)}' (use a tinted token)")
    for m in re.finditer(r"border-(?:left|right)\s*:\s*([2-9]|\d{2,})px", css_nocomment):
        hit("side-stripe", f"border-left/right {m.group(1)}px (side stripes banned)")
    first_end = src.find("</section>")
    if first_end != -1 and len(re.findall(r'class="[^"]*\bbtn-primary\b', src[:first_end])) > 1:
        hit("two-primary", "more than one primary button above the fold")
    p = Text()
    p.feed(src)
    vis = " ".join(p.text)
    if "—" in vis or re.search(r"\s--\s", vis):
        hit("em-dash", "em dash or ' -- ' in visible copy")
    groups = re.findall(r'((?:<(div|article|li)[^>]*class="([^"]+)"[^>]*>(?:(?!</\2>).)*?<svg.*?<h[2-4].*?</\2>\s*){3,})', src, re.S)
    for g in groups:
        hit("card-grid", f"3+ identical '{g[2]}' blocks each with icon + heading (vary them)")
    return hits


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    allhits = []
    for f in sys.argv[1:]:
        allhits += lint(f)
    for h in allhits:
        print(h)
    print(f"{'FAIL' if allhits else 'PASS'}: {len(allhits)} ban hit(s) in {len(sys.argv) - 1} file(s)")
    return 1 if allhits else 0


if __name__ == "__main__":
    sys.exit(main())
