#!/usr/bin/env python3
"""Makes every picture with the logo on it: make_brand.py OUTDIR   (needs rsvg-convert and ImageMagick)

  OUTDIR/branding/     the pictures that replace the engine's own (see layer/brand/files.map)
  OUTDIR/branding/png/ the few icons and drawings that the engine keeps as plain pictures
  OUTDIR/linux/        application icons: <size>.png and scalable.svg
  OUTDIR/windows/      app.ico, document.ico and the pictures in the installer
"""
import os
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "art"), HERE]
import logo  # noqa: E402
import spots  # noqa: E402
import make_icons  # noqa: E402


def run(*cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def png(svg, path, width):
    run("rsvg-convert", "-w", str(width), "-o", path, input=svg.encode())


def write(path, text):
    with open(path, "w") as f:
        f.write(text)


def ico(make, path, sizes):
    """Small sizes as plain bitmaps, because old programs expect those, and the big one packed as PNG."""
    parts = []
    for s in sizes:
        data = subprocess.run(["rsvg-convert", "-w", str(s)], check=True, input=make(s).encode(), stdout=subprocess.PIPE).stdout
        if s < 256:
            one = subprocess.run(["magick", "png:-", "ico:-"], check=True, input=data, stdout=subprocess.PIPE).stdout
            length, start = struct.unpack("<II", one[14:22])
            data = one[start:start + length]
        parts.append((s, data))
    at = 6 + 16 * len(parts)
    head = struct.pack("<HHH", 0, 1, len(parts))
    for s, data in parts:
        head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    with open(path, "wb") as f:
        f.write(head + b"".join(d for _, d in parts))


def word(size, fill):
    return logo.wordmark(size, fill)


BLUE, GREY, RED = "#3579e6", "#8593ad", "#d8473f"


def scene(w, h, *parts):
    """Icons and spot drawings on one canvas: (name, x, y, size, colour) or (spot name, x, y, width)."""
    out = ""
    for p in parts:
        if len(p) == 4:
            inner = spots.svg(p[0]).split(">", 1)[1].rsplit("</svg>", 1)[0]
            scale = p[3] / spots.W
        else:
            inner = make_icons.svg(p[0], ink=p[4], alpha=None).split(">", 1)[1].rsplit("</svg>", 1)[0]
            inner = (f'<g fill="none" stroke="{p[4]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{inner}</g>')
            scale = p[3] / 24
        out += f'<g transform="translate({p[1]} {p[2]}) scale({scale:.4f})">{inner}</g>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{out}</svg>'


PLAIN = {                                                # name: (width, height, what, also at double size)
    "overflow": (218, 134, [("move", 20, 0, 178)], True),
    "buddy": (64, 64, [("glad", -11, 0, 86)], False),
    "pageinfo": (160, 32, [(n, 4 + 32 * i, 4, 24, BLUE) for i, n in enumerate(("info", "image", "newsfeed", "sliders", "lock"))], False),
    "forget": (48, 48, [("broom", 4, 4, 40, BLUE)], True),
    "forget-what": (64, 16, [("cookie", 0, 0, 16, GREY), ("history", 16, 0, 16, GREY), ("window", 32, 0, 16, GREY), ("plus-solid", 48, 0, 16, BLUE)], True),
    "ask": (16, 16, [("help", 0, 0, 16, BLUE)], False),
    "app": (16, 16, [("window", 0, 0, 16, BLUE)], False),
    "save": (16, 16, [("download", 0, 0, 16, BLUE)], False),
    "search": (16, 16, [("search", 0, 0, 16, GREY)], True),
    "folder16": (16, 16, [("folder", 0, 0, 16, BLUE)], False),
    "folder32": (32, 32, [("folder", 2, 2, 28, BLUE)], False),
    "up32": (32, 32, [("up", 2, 2, 28, BLUE)], False),
    "key40": (40, 40, [("key", 3, 3, 34, BLUE)], False),
    "warning48": (48, 48, [("warning", 2, 2, 44, "#e08a00")], False),
    "broken": (140, 120, [("lost", 0, 8, 140)], False),
    "portrait": (24, 24, [("page", 0, 0, 24, BLUE)], False),
    "landscape": (24, 24, [("page-wide", 0, 0, 24, BLUE)], False),
    "camera32": (32, 32, [("camera", 2, 2, 28, BLUE)], False),
    "mic32": (32, 32, [("mic", 2, 2, 28, BLUE)], False),
    "screen32": (32, 32, [("screen", 2, 2, 28, BLUE)], False),
}


def inner_logo():
    return logo.svg(512).split(">", 1)[1].rsplit("</svg>", 1)[0]


def bmp(svg, path, width, height):
    """The old, plain kind of picture that Windows installers want."""
    data = subprocess.run(["rsvg-convert", "-w", str(width), "-h", str(height)], check=True, input=svg.encode(), stdout=subprocess.PIPE).stdout
    subprocess.run(["magick", "png:-", "-background", "white", "-alpha", "remove", "-alpha", "off", "-type", "TrueColor", "BMP3:" + path], check=True, input=data)


def plain(folder):
    os.makedirs(folder, exist_ok=True)
    for name, (w, h, parts, double) in PLAIN.items():
        art = scene(w, h, *parts)
        png(art, os.path.join(folder, name + ".png"), w)
        if double:
            png(art, os.path.join(folder, name + "@2x.png"), w * 2)


def main():
    out = sys.argv[1]
    b, li, w = (os.path.join(out, d) for d in ("branding", "linux", "windows"))
    for d in (b, li, w, os.path.join(w, "tiles")):
        os.makedirs(d, exist_ok=True)
    for name, px in (("about-logo", 192), ("about-logo@2x", 384)):
        png(logo.svg(px), os.path.join(b, name + ".png"), px)
        png(logo.svg(px, private=True), os.path.join(b, name.replace("logo", "logo-private") + ".png"), px)
    for px in (16, 32, 48, 64, 128):
        png(logo.svg(px), os.path.join(b, f"icon{px}.png"), px)
    write(os.path.join(b, "logo.svg"), logo.svg(512))
    write(os.path.join(b, "wordmark.svg"), word(f'width="{logo.WIDTH}" height="64" ', "context-fill light-dark(#12244a, #f2f6ff)"))
    write(os.path.join(b, "document_pdf.svg"), logo.document(256, "pdf"))
    ico(logo.document, os.path.join(b, "document.ico"), (16, 32, 48, 256))
    inner = logo.svg(512).split(">", 1)[1].rsplit("</svg>", 1)[0]
    letters = word("", "#f2f6ff").split(">", 1)[1].rsplit("</svg>", 1)[0]
    png('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 236"><rect width="300" height="236" fill="#0c1a3a"/>'
        f'<g transform="translate(90 34) scale(.47)">{inner}</g><g transform="translate(60 176) scale(.44)" fill="none" stroke="#f2f6ff" '
        f'stroke-width="5" stroke-linecap="round" stroke-linejoin="round">{letters}</g></svg>', os.path.join(b, "about.png"), 300)

    plain(os.path.join(b, "png"))

    for px in (16, 22, 24, 32, 48, 64, 96, 128, 256, 512):
        png(logo.svg(px), os.path.join(li, f"{px}.png"), px)
    write(os.path.join(li, "scalable.svg"), logo.svg(256))

    ico(logo.svg, os.path.join(w, "app.ico"), (16, 20, 24, 32, 40, 48, 64, 128, 256))
    ico(logo.document, os.path.join(w, "document.ico"), (16, 24, 32, 48, 256))
    # the tiles that Windows 10 can show in the Start menu
    for px in (70, 150):
        inset = px * .16 if px == 150 else px * .1
        for name, private in (("", False), ("private-", True)):
            inner = logo.svg(512, private=private).split(">", 1)[1].rsplit("</svg>", 1)[0]
            png(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {px} {px}"><g transform="translate({inset} {inset * .7}) '
                f'scale({(px - 2 * inset) / 512})">{inner}</g></svg>', os.path.join(w, "tiles", f"{name}{px}.png"), px)
    # the installer: a tall picture on its first and last page, and a small one at the top of the others
    letters = word("", "#f2f6ff").split(">", 1)[1].rsplit("</svg>", 1)[0]
    soft = ('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#14306b"/><stop offset=".55" stop-color="#0d1c40"/>'
            '<stop offset="1" stop-color="#081229"/></linearGradient><radialGradient id="l" cx=".5" cy=".36" r=".6"><stop offset="0" stop-color="#2f7bff" '
            'stop-opacity=".55"/><stop offset="1" stop-color="#2f7bff" stop-opacity="0"/></radialGradient></defs>')
    bmp(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 164 314">{soft}<rect width="164" height="314" fill="url(#g)"/><rect width="164" '
        f'height="314" fill="url(#l)"/><g transform="translate(34 66) scale({96 / 512})">{inner_logo()}</g><g transform="translate(17 186) scale(.318)" '
        f'fill="none" stroke="#f2f6ff" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round">{letters}</g><rect x="62" y="222" width="40" '
        f'height="3" rx="1.5" fill="#22d3ee"/></svg>', os.path.join(w, "welcome.bmp"), 164, 314)
    bmp(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 150 57"><rect width="150" height="57" fill="#ffffff"/><g transform="translate(96 5) '
        f'scale({47 / 512})">{inner_logo()}</g></svg>', os.path.join(w, "header.bmp"), 150, 57)
    print("pictures with the logo written to", out)


if __name__ == "__main__":
    main()
