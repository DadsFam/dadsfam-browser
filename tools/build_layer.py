#!/usr/bin/env python3
"""Puts the layer together the way it is installed: build_layer.py OUTDIR --pictures DIR [--version 2.0.0]

  OUTDIR/autoconfig.js dadsfam.cfg policies.json distribution.ini   go into the engine folder
  OUTDIR/dadsfam/       becomes <engine>/dadsfam, which the browser calls resource://dadsfam/
  OUTDIR/brand/         names, pictures and icon templates for the engine tool
  OUTDIR/icons/         window icons
  DIR                   what tools/make_brand.py made
"""
import argparse
import base64
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_icons  # noqa: E402
import make_menus  # noqa: E402

TEXT = (".js", ".mjs", ".cfg", ".ini", ".css", ".html", ".json", ".ftl")
# Ed25519 in a public key file is always these 12 bytes, then the 32 of the key itself.
ED25519_DER = bytes.fromhex("302a300506032b6570032100")


def release_key(path=None):
    """The public half of the DadsFam release key, as the browser keeps it: 32 bytes in base64.
    DFB_RELEASE_KEY may name another public key file, for test builds that sign with a throwaway key."""
    path = path or os.environ.get("DFB_RELEASE_KEY") or os.path.join(ROOT, "packaging", "release-key.pem")
    with open(path, encoding="ascii") as f:
        lines = [ln.strip() for ln in f if ln.strip() and not ln.startswith("-----")]
    der = base64.b64decode("".join(lines), validate=True)
    if len(der) != 44 or not der.startswith(ED25519_DER):
        sys.exit(f"{path}: not an Ed25519 public key")
    return base64.b64encode(der[12:]).decode()


def copy(src, dst, version):
    if os.path.isdir(src):
        os.makedirs(dst, exist_ok=True)
        for name in sorted(os.listdir(src)):
            if not name.startswith((".", "__")):
                copy(os.path.join(src, name), os.path.join(dst, name), version)
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if src.endswith(TEXT):
        with open(src, encoding="utf-8") as f:
            text = f.read().replace("@VERSION@", version)
        if "@RELEASE_KEY@" in text:
            text = text.replace("@RELEASE_KEY@", release_key())
        for line in [ln for ln in text.splitlines() if ln.startswith("/*@include ")]:
            with open(os.path.join(os.path.dirname(src), line[11:].split("*/")[0].strip()), encoding="utf-8") as f:
                text = text.replace(line, f.read())
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--pictures", required=True)
    ap.add_argument("--version", default=open(os.path.join(ROOT, "VERSION")).read().strip())
    a = ap.parse_args()
    layer = os.path.join(ROOT, "layer")
    shutil.rmtree(a.out, ignore_errors=True)
    os.makedirs(a.out)
    with open(os.path.join(a.out, "VERSION"), "w") as f:
        f.write(a.version + "\n")
    for name in ("autoconfig.js", "dadsfam.cfg", "policies.json", "distribution.ini"):
        copy(os.path.join(layer, name), os.path.join(a.out, name), a.version)
    for name in ("ui", "css"):
        copy(os.path.join(layer, name), os.path.join(a.out, "dadsfam", name), a.version)
    copy(os.path.join(layer, "start"), os.path.join(a.out, "dadsfam"), a.version)
    copy(os.path.join(layer, "brand"), os.path.join(a.out, "brand"), a.version)
    copy(os.path.join(a.pictures, "branding"), os.path.join(a.out, "brand", "branding"), a.version)
    copy(os.path.join(a.pictures, "branding", "logo.svg"), os.path.join(a.out, "dadsfam", "logo.svg"), a.version)
    for px in (16, 32, 48, 64, 128):                       # the names the engine looks for on Linux
        copy(os.path.join(a.pictures, "linux", f"{px}.png"), os.path.join(a.out, "icons", f"default{px}.png"), a.version)
    copy(os.path.join(a.pictures, "windows", "app.ico"), os.path.join(a.out, "icons", "main-window.ico"), a.version)
    make_icons.write(os.path.join(a.out, "dadsfam", "icons"), lambda k: make_icons.svg(k, 'width="24" height="24" '))
    make_icons.write(os.path.join(a.out, "brand", "glyphs"), lambda k: make_icons.svg(k, "@SIZE@", "@SW@"))
    make_icons.write_spots(os.path.join(a.out, "brand", "glyphs"), lambda k: make_icons.spots.svg(k, "@SIZE@"))
    make_icons.write_strips(os.path.join(a.out, "brand", "glyphs"))
    with open(os.path.join(a.out, "dadsfam", "css", "menus.css"), "w", encoding="utf-8") as f:
        f.write(make_menus.css(make_icons.G))
    make_icons.write_spots(os.path.join(a.out, "dadsfam", "icons"), lambda k: make_icons.spots.svg(k, 'width="240" height="180" '))


if __name__ == "__main__":
    main()
