"""Little moving pictures and the small pictures of our window that Settings and the add-ons page show.

A strip is a row of frames that the engine slides past a window of one frame; the numbers of frames have to stay what
the engine expects. Each entry is (width, height, content) in the units of the engine's own picture.
"""
from math import cos, pi, sin

from glyphs import G

X = {}


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def frames(count, size, draw):
    return "".join(f'<g transform="translate({i * size[0]} 0)">{draw(i, i / (count - 1))}</g>' for i in range(count))


def glyph(name, px, sw, colour="context-fill", alpha=1.0, more="", move=""):
    """One of our icons inside a frame, px wide."""
    k = px / 24
    lines = "".join(p[1] for p in G[name] if p[0] == "line")
    fills = "".join(p[1] for p in G[name] if p[0] == "fill")
    f = f'<path d="{fills}" fill="{colour}" stroke="none"/>' if fills else ""
    o = f' opacity="{alpha:.2f}"' if alpha < 1 else ""
    return (f'<g transform="{move}scale({k:.4f})" fill="none" stroke="{colour}" stroke-width="{sw / k:.2f}" stroke-linecap="round" '
            f'stroke-linejoin="round"{o}><path d="{lines}"{more}/>{f}</g>')


def arc(cx, cy, r, start, sweep, sw, colour="context-fill", alpha=1.0):
    """Part of a ring, clockwise, angles in turns from the top."""
    o = f' opacity="{alpha:.2f}"' if alpha < 1 else ""
    if sweep >= .999:
        return f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{colour}" stroke-width="{sw}"{o}/>'
    a, b = 2 * pi * start - pi / 2, 2 * pi * (start + sweep) - pi / 2
    return (f'<path d="M{cx + r * cos(a):.2f} {cy + r * sin(a):.2f}A{r} {r} 0 {int(sweep > .5)} 1 {cx + r * cos(b):.2f} {cy + r * sin(b):.2f}" '
            f'fill="none" stroke="{colour}" stroke-width="{sw}" stroke-linecap="round"{o}/>')


# ---- a tab that is loading: a ring that goes round once while its length breathes ----
X["strip-loading"] = (480, 16, frames(30, (16, 16), lambda i, t: arc(8, 8, 6, 0, 1, 1.8, alpha=.22) +
                                      arc(8, 8, 6, i / 30 - .1 * sin(2 * pi * i / 30), .34 + .12 * sin(2 * pi * i / 30), 1.8)))
X["spinner"] = (16, 16, '<circle cx="8" cy="8" r="6" fill="none" stroke="context-fill" stroke-opacity="context-fill-opacity" '
                'stroke-width="1.8" opacity=".22"/><path d="M8 2a6 6 0 0 1 6 6" fill="none" stroke="context-fill" '
                'stroke-opacity="context-fill-opacity" stroke-width="1.8" stroke-linecap="round"><animateTransform attributeName="transform" '
                'type="rotate" from="0 8 8" to="360 8 8" dur="0.9s" repeatCount="indefinite"/></path>')
# ---- a tick that draws itself ----
X["strip-check"] = (304, 16, frames(19, (16, 16), lambda i, t: "" if i == 0 else
                                    f'<path d="M3 8.600 6.500 12 13.200 4.600" fill="none" stroke="context-fill" stroke-opacity="context-fill-opacity" '
                                    f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{15 * ease(t * 1.15):.2f} 40"/>'))
# ---- the "more buttons" arrows, when a button moves in there ----
X["strip-chevrons"] = (848, 16, frames(53, (16, 16), lambda i, t: glyph("chevrons-right", 16, 1.4, "context-fill", 1 - ease(min(t, 1 - t) * 4)) +
                                       glyph("chevrons-right", 16, 1.4, "context-stroke", ease(min(t, 1 - t) * 4))))


# ---- downloads: the arrow drops into its tray, then the ring starts; at the end the ring becomes a tick ----
def start(i, _):
    out = ""
    if i < 22:
        t = i / 21
        drop = -5 * (1 - ease(t * 2)) if t < .5 else 0
        fade = 1 if i < 14 else 1 - ease((i - 13) / 8)
        tray = '<path d="M3.500 13.500v1a2.200 2.200 0 0 0 2.200 2.200h8.600a2.200 2.200 0 0 0 2.200-2.200v-1" '
        arrow = f'<path transform="translate(0 {drop:.2f})" d="M10 3.300v8.800M6.400 8.800 10 12.400l3.600-3.600" '
        same = 'fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        out += f'<g opacity="{fade:.2f}">{tray}{same}{arrow}{same}</g>'
    if i > 15:
        out += arc(10, 10, 8, 0, min(1, ease((i - 15) / 24)), 1.6, alpha=.35)
    return out


def finish(i, _):
    out = ""
    if i < 30:
        out += arc(10, 10, 8, 0, 1, 1.6, alpha=1 if i < 22 else 1 - ease((i - 21) / 8))
        out += (f'<path d="M6.200 10.400 8.900 13.100l5-5.700" fill="none" stroke="context-fill" stroke-width="1.7" stroke-linecap="round" '
                f'stroke-linejoin="round" stroke-dasharray="{12 * ease(i / 16):.2f} 40" opacity="{1 if i < 22 else 1 - ease((i - 21) / 8):.2f}"/>')
    if i > 24:
        out += glyph("download", 20, 1.6, "context-stroke", ease((i - 24) / 13))
    return out


X["strip-download"] = (860, 20, frames(43, (20, 20), start))
X["strip-downloaded"] = (800, 20, frames(40, (20, 20), finish))


# ---- "forget this session": the flame flares up when the pointer is on it (used as a mask) ----
def flare(i, t):
    k = 1 + .16 * sin(pi * t)
    lean = 7 * sin(2 * pi * t)
    d = "M8.100 2c.5 2.300-1 3.500-2.300 5C4.700 8.300 3.600 9.600 3.600 11.500a4.400 4.400 0 0 0 8.800 0c0-1.800-.8-3.200-1.700-4.200-.3 1-.9 1.600-1.600 1.800C9.600 6.400 9.500 3.800 8.100 2z"
    return f'<path transform="translate(8 17) rotate({lean:.1f}) scale({k:.3f}) translate(-8 -16.500)" d="{d}" fill="#000"/>'


X["strip-flame"] = (320, 18, frames(20, (16, 18), flare))

# ---- where a dragged tab, button or bookmark will land ----
def marker(w, h):
    c = w / 2
    return (f'<rect x="{c - 2.5}" y="1" width="5" height="{h - 2}" rx="2.500" fill="#fff" opacity=".95"/>'
            f'<rect x="{c - 1.25}" y="2.250" width="2.500" height="{h - 4.5}" rx="1.250" fill="#1f6fe6"/>')


X["drop-button"] = (8, 18, marker(8, 18))
X["drop-tab"] = (12, 29, marker(12, 29))
X["grip-strip"] = (4, 22, "".join(f'<circle cx="2" cy="{2 + 4.5 * i}" r="1.200" fill="context-fill" fill-opacity="context-fill-opacity"/>' for i in range(5)))


# ---- scrolling with the middle mouse button ----
def arrows(w, h, dirs):
    cx, cy = w / 2, h / 2
    d = {"u": f"M{cx - 3} 4.200 {cx} 1.400l3 2.800", "d": f"M{cx - 3} {h - 4.2} {cx} {h - 1.4}l3-2.800",
         "l": f"M4.200 {cy - 3} 1.400 {cy}l2.800 3", "r": f"M{w - 4.2} {cy - 3} {w - 1.4} {cy}l-2.800 3"}
    return (f'<path d="{"".join(d[k] for k in dirs)}" fill="none" stroke="#1b4fb0" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round"/><circle cx="{cx}" cy="{cy}" r="1.900" fill="#1b4fb0"/>')


X["scroll-all"] = (22, 22, arrows(22, 22, "udlr"))
X["scroll-v"] = (10, 22, arrows(10, 22, "ud"))
X["scroll-h"] = (22, 10, arrows(22, 10, "lr"))

# ---- small pictures of our window ----
LIGHT = dict(win="#e9eff9", card="#ffffff", line="#c3d0e6", ink="#33466e", soft="#9fb1cf", page="#ffffff", pageink="#c9d5e8")
DARK = dict(win="#0f1b3a", card="#1c2c55", line="#2d4072", ink="#dfe9ff", soft="#7f93bf", page="#1c2c55", pageink="#3d5289")


def bar(x, y, w, h, fill, r=None):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{h / 2 if r is None else r:g}" fill="{fill}"/>'


def theme_picture(c):
    dots = "".join(bar(16, y, 20, 12, "#2b4684" if i else "#2f6fe8", 4) for i, y in enumerate((12, 32, 52, 72)))
    return (bar(0, 0, 680, 92, c["win"], 0) + bar(0, 0, 52, 92, "#0b1838", 0) + dots + bar(68, 14, 10, 10, c["soft"]) + bar(88, 14, 10, 10, c["soft"]) +
            bar(120, 8, 470, 22, c["card"]) + bar(132, 14, 10, 10, "#2ea36a") + bar(152, 16, 190, 6, c["ink"]) + bar(614, 14, 10, 10, c["soft"]) +
            bar(638, 14, 10, 10, c["soft"]) + bar(64, 40, 132, 20, c["card"]) + bar(78, 47, 84, 6, c["ink"]) + bar(216, 47, 78, 6, c["soft"]) +
            bar(326, 47, 78, 6, c["soft"]) + bar(64, 68, 604, 40, c["card"], 10))


X["theme-light"] = (680, 92, theme_picture(LIGHT))
X["theme-dark"] = (680, 92, theme_picture(DARK))
X["theme-auto"] = (680, 92, theme_picture(LIGHT) + '<clipPath id="h"><path d="M380 0h300v92H300z"/></clipPath><g clip-path="url(#h)">' +
                   theme_picture(DARK) + "</g>")


def small(c, page, ink, side=False):
    tabs = (bar(13, 13, 10, 3.5, c["card"]) + bar(13, 19, 8, 2, c["soft"]) + bar(13, 24, 8, 2, c["soft"]) + bar(26, 11, 25, 28, page, 3) if side else
            bar(12, 11, 12, 4.5, c["card"]) + bar(27, 12.5, 9, 1.8, c["soft"]) + bar(39, 12.5, 9, 1.8, c["soft"]) + bar(12, 18, 39, 21, page, 3))
    x = 29 if side else 16
    text = bar(x, 23, 15, 2, ink) + bar(x, 28, 11, 2, ink) + bar(x, 33, 18, 2, ink)
    return (bar(0, 0, 54, 42, c["win"], 5) + '<path d="M5 0h4v42H5a5 5 0 0 1-5-5V5a5 5 0 0 1 5-5z" fill="#0b1838"/>' +
            "".join(bar(2.5, y, 4, 4, "#2f6fe8" if y == 4 else "#41598f", 1.2) for y in (4, 11, 18)) + bar(12, 3.5, 39, 5, c["card"]) + tabs + text)


X["layout-top"] = (54, 42, small(LIGHT, "#ffffff", "#c9d5e8"))
X["layout-side"] = (54, 42, small(LIGHT, "#ffffff", "#c9d5e8", True))
X["web-light"] = (54, 42, small(LIGHT, "#ffffff", "#a9bad6"))
X["web-dark"] = (54, 42, small(LIGHT, "#1a2748", "#7488b4"))


def density(gap):
    rows = "".join(f'<path d="M9 {16 + d}h14" stroke="#2f78ea" stroke-width="2.200" stroke-linecap="round"/>' for d in (-gap, 0, gap))
    return f'<rect x="3" y="3" width="26" height="26" rx="6" fill="#3d8bfd" fill-opacity=".12" stroke="#8fa0bd" stroke-width="1.800"/>{rows}'


X["density-compact"] = (32, 32, density(4))
X["density-normal"] = (32, 32, density(5.6))
X["density-touch"] = (32, 32, density(7.4))

# ---- a panel with a switch, and the spelling menu ----
CARD = '<rect x="8" y="{y}" width="{w}" height="{h}" rx="12" fill="#fff" stroke="#c3d0e6" stroke-width="1.500"/>'
X["panel-switch"] = (150, 118, CARD.format(y=8, w=134, h=102) + bar(22, 24, 62, 8, "#33466e") + bar(22, 38, 92, 6, "#b6c5de") +
                     '<path d="M8 56h134" stroke="#dbe4f3" stroke-width="1.500"/>' + bar(22, 70, 34, 18, "#1f63e0") +
                     '<circle cx="47" cy="79" r="6.500" fill="#fff"/>' + bar(66, 72, 58, 6, "#33466e") + bar(66, 84, 44, 5, "#b6c5de"))
X["panel-spelling"] = (162, 100, bar(6, 8, 74, 8, "#9fb1cf") + '<path d="M6 21q4-3.500 8 0t8 0 8 0 8 0 8 0" fill="none" stroke="#d3344a" stroke-width="2"/>' +
                       bar(6, 34, 50, 8, "#9fb1cf") + '<rect x="60" y="26" width="96" height="80" rx="12" fill="#fff" stroke="#c3d0e6" stroke-width="1.500"/>' +
                       '<rect x="70" y="38" width="14" height="14" rx="4" fill="#1f63e0"/><path d="M73.500 45l2.600 2.600 4.600-5" fill="none" stroke="#fff" '
                       'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' + bar(92, 41, 50, 8, "#33466e") + bar(92, 62, 40, 7, "#b6c5de") + bar(92, 80, 46, 7, "#b6c5de"))


def svg(name, size=""):
    w, h, inner = X[name]
    return f'<svg xmlns="http://www.w3.org/2000/svg" {size}viewBox="0 0 {w} {h}">{inner}</svg>\n'
