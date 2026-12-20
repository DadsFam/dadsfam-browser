#!/usr/bin/env python3
"""Turns art/glyphs.py into SVG files.

  make_icons.py ui DIR          plain icons for our own menus, panels and pages (resource://dadsfam/icons/)
  make_icons.py templates DIR   the same with @SIZE@ and @SW@ left open; the engine tool fills in each stock file's size
  make_icons.py sheet FILE      one picture of the whole family, to look at
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "art"))
from glyphs import G  # noqa: E402
import spots  # noqa: E402
import strips  # noqa: E402

TINT = ".17"


def body(parts, ink="context-fill", alpha="context-fill-opacity", uid="m"):
    a = f' fill-opacity="{alpha}"' if alpha else ""
    tints = "".join(f'<path d="{p[1]}"/>' for p in parts if p[0] == "tint")
    out = f'<g opacity="{TINT}" fill="{ink}"{a} stroke="none">{tints}</g>' if tints else ""
    lines = "".join(p[1] for p in parts if p[0] == "line")
    if lines:
        out += f'<path d="{lines}"/>'
    fills = "".join(p[1] for p in parts if p[0] == "fill")
    if fills:
        out += f'<path d="{fills}" fill="{ink}"{a} stroke="none"/>'
    for p in parts:
        if p[0] != "solid":
            continue
        cut = "".join(f'<path d="{c}" stroke="#000" stroke-width="2.3"/>' for c in p[2])
        cut += "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#000" stroke="none"/>' for x, y, r in p[3])
        if cut:
            out += (f'<mask id="{uid}" maskUnits="userSpaceOnUse" x="0" y="0" width="24" height="24" stroke-opacity="1">'
                    f'<path d="{p[1]}" fill="#fff" stroke="none"/>{cut}</mask>'
                    f'<path d="M0 0h24v24H0z" mask="url(#{uid})" fill="{ink}"{a} stroke="none"/>')
        else:
            out += f'<path d="{p[1]}" fill="{ink}"{a}/>'
    return out


def svg(name, size="", sw="1.85", ink="context-fill", alpha="context-fill-opacity"):
    """One icon. Lines name black as a second choice: where the engine uses a picture as a stencil (the PDF reader does)
    there is no colour to take over, and a line without one would not be drawn at all."""
    so = f' stroke-opacity="{alpha}"' if alpha else ""
    second = " #000" if ink == "context-fill" else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" {size}viewBox="0 0 24 24" fill="none" stroke="{ink}{second}"{so} '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{body(G[name], ink, alpha)}</svg>\n')


def write(d, make):
    os.makedirs(d, exist_ok=True)
    for name in G:
        with open(os.path.join(d, name + ".svg"), "w") as f:
            f.write(make(name))
    print(f"{len(G)} icons written to {d}")


def write_spots(d, make):
    os.makedirs(d, exist_ok=True)
    for name in spots.SPOTS:
        with open(os.path.join(d, "art-" + name + ".svg"), "w") as f:
            f.write(make(name))


def write_strips(d):
    for name in strips.X:
        with open(os.path.join(d, name + ".svg"), "w") as f:
            f.write(strips.svg(name, "@SIZE@"))


def sheet(path, cols=16):
    cell_w, cell_h = 92, 84
    rows = -(-len(G) // cols)
    w, h = cols * cell_w, rows * cell_h
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h * 1}" font-family="Noto Sans" font-size="9">'
           f'<rect width="{w}" height="{h}" fill="#fff"/>']
    for i, name in enumerate(G):
        x, y = (i % cols) * cell_w, (i // cols) * cell_h
        out.append(f'<g transform="translate({x + 12} {y + 10}) scale(1.7)" fill="none" stroke="#17377a" stroke-width="1.85" '
                   f'stroke-linecap="round" stroke-linejoin="round">{body(G[name], "#17377a", "", "a" + str(i))}</g>')
        out.append(f'<g transform="translate({x + 62} {y + 22}) scale(.6667)" fill="none" stroke="#17377a" stroke-width="1.95" '
                   f'stroke-linecap="round" stroke-linejoin="round">{body(G[name], "#17377a", "", "b" + str(i))}</g>')
        out.append(f'<text x="{x + cell_w / 2}" y="{y + 70}" text-anchor="middle" fill="#555">{name}</text>')
    out.append("</svg>")
    with open(path, "w") as f:
        f.write("".join(out))


if __name__ == "__main__":
    what, where = sys.argv[1:3]
    if what == "ui":
        write(where, lambda k: svg(k, 'width="24" height="24" '))
    elif what == "templates":
        write(where, lambda k: svg(k, "@SIZE@", "@SW@"))
        write_spots(where, lambda k: spots.svg(k, "@SIZE@"))
        write_strips(where)
    elif what == "sheet":
        sheet(where)
