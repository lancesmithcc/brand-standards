#!/usr/bin/env python3
"""Scaffold a brand folder (default ./brand) from the skill templates.

  python3 new-brand.py [brand_dir] [--force]

Creates:
  brand/brand-standards.json          template, $schema -> ./brand-standards.schema.json
  brand/brand-standards.schema.json   copy of the versioned schema (so the folder validates anywhere)
  brand/logo/source/  brand/fonts/  brand/assets/img/
Refuses to overwrite an existing brand-standards.json unless --force.
"""
import argparse
import datetime
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brandlib as bl  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("brand_dir", nargs="?", default="brand")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    d = os.path.abspath(a.brand_dir)
    target = os.path.join(d, "brand-standards.json")
    if os.path.exists(target) and not a.force:
        print(f"ERROR: {target} exists. Edit it, or pass --force to start over.", file=sys.stderr)
        return 1
    for sub in ("logo/source", "fonts", "assets/img"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    shutil.copyfile(bl.BUNDLED_SCHEMA, os.path.join(d, "brand-standards.schema.json"))
    with open(os.path.join(bl.SKILL_DIR, "templates", "brand-standards.json")) as f:
        data = json.load(f)
    data["$schema"] = "./brand-standards.schema.json"
    data["schema_version"] = bl.SCHEMA_VERSION
    data["meta"]["updated"] = datetime.date.today().isoformat()
    bl.save(target, data)
    print(f"Scaffolded {d}\n  fill every {{{{...}}}} in brand-standards.json, then run logo-kit.py, contrast.py, validate.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
