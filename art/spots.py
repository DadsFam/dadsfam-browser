"""Our own pictures for empty lists, error pages and little notices, in place of the engine maker's fox.

Everything is built from a few parts: a soft round backdrop with part of the logo's ring, and Buddy, a shield with a
face. The pictures have no background of their own and only use colours that show up on light and on dark.
tools/make_icons.py writes them as art-*.svg, with the size left open like the icons.
"""
DEFS = (
    '<defs><linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6db0ff"/><stop offset="1" '
    'stop-color="#1f63e0"/></linearGradient><linearGradient id="r" x1="0" y1="0" x2="1" y2="1"><stop offset="0" '
    'stop-color="#22d3ee"/><stop offset=".55" stop-color="#3d8bfd"/><stop offset="1" stop-color="#7c5cff"/></linearGradient>'
    '<linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4fe0f2"/><stop offset="1" '
    'stop-color="#12a5cf"/></linearGradient><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" '
    'stop-color="#a9b8d2"/><stop offset="1" stop-color="#7d8fb0"/></linearGradient></defs>')
W, H = 240, 180


def back(dots=True, ring=True):
    s = '<circle cx="120" cy="92" r="80" fill="#3d8bfd" opacity=".14"/>'
    if ring:
        s += ('<path d="M47 59A80 80 0 0 1 131 13M197 115A80 80 0 0 1 128 171.600" fill="none" stroke="url(#r)" '
              'stroke-width="6" stroke-linecap="round"/>')
    if dots:
        s += ('<circle cx="33" cy="84" r="4" fill="#22d3ee"/><circle cx="208" cy="60" r="5" fill="#7c5cff"/>'
              '<circle cx="190" cy="32" r="3" fill="#6db0ff"/><circle cx="54" cy="150" r="3.500" fill="#6db0ff"/>')
    return s


def at(x, y, inner, scale=1, turn=0):
    t = f"translate({x} {y})" + (f" rotate({turn})" if turn else "") + (f" scale({scale})" if scale != 1 else "")
    return f'<g transform="{t}">{inner}</g>'


SHIELD = "M0-48 40-33V4c0 27-16 43-40 52C-24 47-40 31-40 4v-37z"
FACES = {
    "happy": ('<ellipse cx="-14" cy="-7" rx="5" ry="7"/><ellipse cx="14" cy="-7" rx="5" ry="7"/>', "M-11 12q11 11 22 0"),
    "glad": ("", "M-21-5q7-9 14 0M7-5q7-9 14 0M-12 11q12 13 24 0"),
    "worried": ('<ellipse cx="-14" cy="-3" rx="5" ry="6.500"/><ellipse cx="14" cy="-3" rx="5" ry="6.500"/>',
                "M-24-15l13-6M24-15l-13-6M-8 19q8-8 16 0"),
    "asleep": ("", "M-21-5q7 7 14 0M7-5q7 7 14 0M-5 15h10"),
    "look": ('<ellipse cx="-9" cy="-10" rx="5" ry="7"/><ellipse cx="19" cy="-10" rx="5" ry="7"/>', "M-4 11q9 8 18 0"),
}


def buddy(mood="happy", fill="b"):
    eyes, lines = FACES[mood]
    return (f'<path d="{SHIELD}" fill="url(#{fill})" stroke="url(#{fill})" stroke-width="10" stroke-linejoin="round"/>'
            f'<path d="M0-48 40-33V4c0 27-16 43-40 52z" fill="#0b2f7d" opacity=".16"/>'
            f'<g fill="#fff">{eyes}</g><path d="{lines}" fill="none" stroke="#fff" stroke-width="4.500" stroke-linecap="round" '
            f'stroke-linejoin="round"/>')


def arm(d):
    return f'<path d="{d}" fill="none" stroke="#1f63e0" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>'


def window(w, h, fill="b", inside="", head=15):
    r = 10
    return (f'<rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" rx="{r}" fill="url(#{fill})"/>'
            f'<rect x="{-w / 2 + 5}" y="{-h / 2 + head}" width="{w - 10}" height="{h - head - 5}" rx="6" fill="#fff" opacity=".93"/>'
            + "".join(f'<circle cx="{-w / 2 + 10 + 8 * i}" cy="{-h / 2 + head / 2 + .5}" r="2.300" fill="#fff"/>' for i in range(3))
            + inside)


def phone(w, h, fill="c", inside=""):
    return (f'<rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" rx="9" fill="url(#{fill})"/>'
            f'<rect x="{-w / 2 + 4.500}" y="{-h / 2 + 9}" width="{w - 9}" height="{h - 20}" rx="4" fill="#fff" opacity=".93"/>'
            f'<circle cx="0" cy="{h / 2 - 5.500}" r="2.200" fill="#fff"/>' + inside)


def lines(*rows, colour="#9db9e8"):
    return "".join(f'<rect x="{x}" y="{y}" width="{w}" height="5" rx="2.500" fill="{colour}"/>' for x, y, w in rows)


TICK = '<path d="M-17 1-5 13 17-12" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
BANG = '<path d="M0-24V4" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round"/><circle cx="0" cy="22" r="6" fill="#fff"/>'
CROSS = '<path d="M-14-14 14 14M14-14-14 14" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round"/>'


def shield(mark, fill="b"):
    return (f'<path d="{SHIELD}" fill="url(#{fill})" stroke="url(#{fill})" stroke-width="10" stroke-linejoin="round"/>'
            f'<path d="M0-48 40-33V4c0 27-16 43-40 52z" fill="#0b2f7d" opacity=".16"/>' + mark)


def badge(mark, colour, r=17):
    return f'<circle r="{r + 4}" fill="#fff" opacity=".96"/><circle r="{r}" fill="{colour}"/><g transform="scale({r / 34})">{mark}</g>'


LOCK = ('<path d="M-11-8v-9a11 11 0 0 1 22 0v9" fill="none" stroke="#12a5cf" stroke-width="6"/><rect x="-18" y="-9" width="36" '
        'height="29" rx="8" fill="url(#c)"/><circle cx="0" cy="3" r="4" fill="#fff"/><path d="M0 4v7" stroke="#fff" '
        'stroke-width="4" stroke-linecap="round"/>')
TILE = '<rect x="-17" y="-17" width="34" height="34" rx="9" fill="url(#%s)"/>'
AMBER = ('<linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc658"/><stop offset="1" '
         'stop-color="#e58a00"/></linearGradient>')
CONFETTI = "".join(f'<rect x="{x}" y="{y}" width="11" height="5" rx="2.500" fill="{c}" transform="rotate({a} {x} {y})"/>'
                   for x, y, c, a in ((48, 40, "#22d3ee", 30), (84, 14, "#7c5cff", -20), (150, 18, "#3d8bfd", 40),
                                      (186, 48, "#22d3ee", -35), (40, 108, "#7c5cff", 60), (200, 104, "#6db0ff", 20),
                                      (62, 70, "#6db0ff", -50), (178, 82, "#ffb02e", 65), (112, 8, "#ffb02e", 15)))

SPOTS = {
    "hello": back() + arm("M162 98q16-4 20-22") + arm("M78 100q-14 6-17 18") + at(120, 92, buddy("happy")),
    "worried": back() + arm("M79 104q-12 8-12 20M161 104q12 8 12 20") + at(120, 92, buddy("worried")),
    "glad": back(dots=False) + CONFETTI + arm("M162 90q18-8 20-26M78 90q-18-8-20-26") + at(120, 94, buddy("glad")),
    "offline": back() + '<path d="M8 150c26 10 44 6 60-6M232 150c-26 10-44 6-60-6" fill="none" stroke="#7c5cff" stroke-width="6" '
               'stroke-linecap="round"/>' + arm("M79 104q-12 12-8 28M161 104q12 12 8 28") + at(120, 84, buddy("worried")) +
               at(76, 142, '<rect x="-15" y="-10" width="24" height="20" rx="6" fill="url(#r)"/><path d="M9-5h9M9 5h9" '
                           'stroke="#a9b8d2" stroke-width="4" stroke-linecap="round"/>', turn=-8) +
               at(164, 142, '<rect x="-9" y="-12" width="25" height="24" rx="7" fill="url(#r)"/><path d="M-4-5h6M-4 5h6" '
                            'stroke="#fff" stroke-width="3.500" stroke-linecap="round"/>', turn=8),
    "lock": back() + at(120, 80, buddy("happy")) + arm("M80 92q0 26 20 34M160 92q0 26-20 34") + at(120, 134, LOCK),
    "shield": back() + at(120, 90, shield(TICK)),
    "shield-off": at(120, 90, shield(CROSS, "g")),
    "shield-warn": AMBER + at(120, 90, shield(BANG, "a")),
    "addons": back() + at(98, 74, TILE % "b") + at(98, 114, TILE % "b") + at(138, 114, TILE % "b") +
              at(150, 62, TILE % "c" + '<path d="M-7 0H7M0-7V7" stroke="#fff" stroke-width="4.500" stroke-linecap="round"/>', turn=14),
    "addons-done": back() + at(104, 78, TILE % "b", 1.1) + at(104, 121, TILE % "b", 1.1) + at(147, 121, TILE % "b", 1.1) +
                   at(147, 78, TILE % "b", 1.1) + at(166, 56, badge(TICK, "#159a63")),
    "paint": back() + at(112, 92, '<path d="M0-48c-30 0-52 20-52 46S-30 46-4 46c10 0 13-6 10-14-4-11 3-18 15-18h14c12 0 19-8 '
             '19-20C54-30 30-48 0-48z" fill="url(#b)"/><circle cx="-28" cy="-4" r="8" fill="#22d3ee"/><circle cx="-12" cy="-26" r="8" '
             'fill="#fff"/><circle cx="14" cy="-28" r="8" fill="#ffb02e"/><circle cx="34" cy="-10" r="8" fill="#7c5cff"/>') +
             at(176, 108, '<path d="M0-34v36" stroke="#a9b8d2" stroke-width="9" stroke-linecap="round"/><path d="M-8 6h16v12c0 8-4 '
                          '14-8 20-4-6-8-12-8-20z" fill="url(#c)"/>', turn=24),
    "devices": back() + at(104, 92, window(108, 76, inside=at(0, 4, buddy("glad"), .45))) +
               '<rect x="38" y="132" width="132" height="8" rx="4" fill="#6db0ff"/>' + at(176, 112, phone(38, 66, inside=at(0, 0, shield(TICK), .24))),
    "devices-off": back(dots=False) + at(104, 92, window(108, 76, "g", inside=at(0, 4, buddy("worried", "g"), .45))) +
                   '<rect x="38" y="132" width="132" height="8" rx="4" fill="#a9b8d2"/>' + at(176, 112, phone(38, 66, "g")) +
                   AMBER + at(176, 70, badge(BANG, "#e58a00")),
    "tabs": back() + at(138, 70, '<rect x="-46" y="-34" width="92" height="68" rx="10" fill="#7c5cff" opacity=".75"/>') +
            at(126, 82, '<rect x="-46" y="-34" width="92" height="68" rx="10" fill="#22b8e0"/>') +
            at(112, 96, window(96, 72, inside=lines((-36, -10, 44), (-36, 2, 60), (-36, 14, 30)))),
    "bookmark": back() + at(120, 90, '<path d="M-28-46h56a8 8 0 0 1 8 8v88L0 26l-36 24v-88a8 8 0 0 1 8-8z" fill="url(#b)" stroke="url(#b)" '
                '"stroke-width"="4" stroke-linejoin="round"/><path d="M0-30l7 14 15.500 2.200-11.200 11 2.600 15.500L0 5.400-13.900 12.700l2.600-15.500-11.200-11L-7-16z" '
                'fill="#fff"/>'.replace('"stroke-width"="4"', 'stroke-width="4"')),
    "sync": back() + at(120, 92, '<path d="M-38-6A39 39 0 0 1 30-25M38 6A39 39 0 0 1-30 25" fill="none" stroke="url(#r)" stroke-width="12" '
                                 'stroke-linecap="round"/><path d="M35-47v24H11M-35 47V23H-11" fill="none" stroke="url(#r)" stroke-width="12" '
                                 'stroke-linecap="round" stroke-linejoin="round"/>'),
    "people": back() + at(120, 100, buddy("look")) + "".join(
        at(x, y, f'<circle r="18" fill="url(#{f})"/>' + i) for x, y, f, i in (
            (46, 78, "c", '<path d="M-7-6h14v13H-7zM-3-6v-3h6v3" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>'),
            (84, 30, "r", '<path d="M0-8l2.500 5 5.500.8-4 3.900.9 5.500L0 4.600l-4.900 2.600.9-5.500-4-3.900 5.500-.8z" fill="#fff"/>'),
            (156, 30, "c", '<path d="M0 8C-9 2-9-7-3.500-7 -1-7 0-4.500 0-4.500S1-7 3.500-7C9-7 9 2 0 8z" fill="#fff"/>'),
            (194, 78, "r", '<circle r="8" fill="none" stroke="#fff" stroke-width="3"/><path d="M0-4v4l3 2.500" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'))),
    "box": back() + at(120, 72, buddy("happy"), .8) + at(120, 124, '<path d="M-48-24h96v42a9 9 0 0 1-9 9h-78a9 9 0 0 1-9-9z" fill="url(#c)"/>'
           '<path d="M-54-30h108v12h-108z" fill="#4fe0f2" stroke="#4fe0f2" stroke-width="4" stroke-linejoin="round"/><path d="M-12 2h24" '
           'stroke="#fff" stroke-width="6" stroke-linecap="round"/>'),
    "move": back() + at(80, 92, window(70, 60, "g", inside=lines((-26, -6, 34), (-26, 6, 24)))) + at(168, 92, window(76, 66, inside=at(0, 5, buddy("glad"), .36))) +
            '<path d="M96 140h44M128 128l13 12-13 12" fill="none" stroke="#12a5cf" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>',
    "lost": back() + at(120, 92, window(124, 92, inside=at(0, 6, '<path d="M-13-12a13 13 0 1 1 19 12c-4 2.300-6 5-6 10" fill="none" '
            'stroke="#1f63e0" stroke-width="9" stroke-linecap="round"/><circle cy="24" r="5.500" fill="#1f63e0"/>'))),
    "stopped": AMBER + back() + at(112, 92, window(124, 92, inside=at(0, 6, buddy("worried"), .52))) + at(172, 130, badge(BANG, "#e58a00", 20)),
    "calendar": back() + at(120, 94, '<rect x="-46" y="-40" width="92" height="84" rx="13" fill="url(#b)"/><rect x="-38" y="-16" width="76" '
                'height="52" rx="7" fill="#fff" opacity=".93"/><path d="M-22-48v14M22-48v14" stroke="#12a5cf" stroke-width="8" stroke-linecap="round"/>' +
                at(0, 10, '<path d="M-17 1-5 13 17-12" fill="none" stroke="#1f63e0" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>')),
    "globe": back() + at(120, 92, '<circle r="46" fill="url(#b)"/><path d="M-46 0h92M0-46c-26 24-26 68 0 92M0-46c26 24 26 68 0 92" fill="none" '
             'stroke="#fff" stroke-width="4.500" opacity=".9"/>') + at(162, 126, LOCK, .9),
    "mail": back() + at(116, 94, '<rect x="-52" y="-34" width="104" height="72" rx="12" fill="url(#b)"/><path d="M-46-26 0 10l46-36" fill="none" '
            'stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>') + at(168, 62, shield(TICK), .42),
    "blank": "",
}


def svg(name, size=""):
    box = "0 0 1 1" if name == "blank" else f"0 0 {W} {H}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" {size}viewBox="{box}">{DEFS if name != "blank" else ""}{SPOTS[name]}</svg>\n'
