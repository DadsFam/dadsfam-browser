"""The DadsFam Browser logo: the shield inside its ring, on a navy square. One drawing, with less detail when it gets
small so that it stays sharp in a task bar.

  full     64 pixels and up     ring, orbit and glow
  medium   28 to 63             a thicker ring, no orbit
  small    under 28             only the shield
"""
SHIELD = "M128 70 172 86v37c0 28-17 49-44 61-27-12-44-33-44-61V86z"
BIG = "M128 40 198 66v57c0 44-27 77-70 97-43-20-70-53-70-97V66z"


def level(px):
    return "small" if px < 28 else "medium" if px < 64 else "full"


def defs(private=False):
    a, b = ("#1b1140", "#3b2a86") if private else ("#0a1734", "#17396f")
    s1, s2 = ("#a797ff", "#5a3fd6") if private else ("#62abff", "#1c62cf")
    return (f'<defs><linearGradient id="sq" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/><stop offset="1" '
            f'stop-color="{b}"/></linearGradient><linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" '
            f'stop-color="#22d3ee"/><stop offset=".5" stop-color="#3d8bfd"/><stop offset="1" stop-color="#8a6bff"/></linearGradient>'
            f'<linearGradient id="sh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{s1}"/><stop offset="1" '
            f'stop-color="{s2}"/></linearGradient><radialGradient id="gl" cx=".5" cy=".48" r=".5"><stop offset="0" '
            f'stop-color="#4c97ff" stop-opacity=".6"/><stop offset="1" stop-color="#3d8bfd" stop-opacity="0"/></radialGradient></defs>')


def shield(path, edge, tick, width):
    return (f'<path d="{path}" fill="url(#sh)" stroke="#d6e7ff" stroke-width="{edge}" stroke-linejoin="round"/>'
            f'<path d="{tick}" fill="none" stroke="#fff" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/>')


def mark(detail="full"):
    """The ring and the shield, without the square."""
    if detail == "small":
        return shield(BIG, 8, "M96 128l23 23 42-48", 21)
    if detail == "medium":
        return ('<circle cx="128" cy="128" r="84" fill="none" stroke="url(#ring)" stroke-width="18"/>' +
                at_middle(shield("M128 66 178 84v41c0 32-19 55-50 69-31-14-50-37-50-69V84z", 5, "M105 128l17 17 31-36", 15)))
    orbit = 'fill="none" stroke="url(#ring)" stroke-width="6" stroke-linecap="round" transform="rotate(-24 128 126)"'
    return ('<circle cx="128" cy="126" r="106" fill="url(#gl)"/>'
            '<circle cx="128" cy="126" r="79" fill="none" stroke="url(#ring)" stroke-width="13"/>'
            f'<path d="M44 126c0-18 37-32 84-32s84 14 84 32" {orbit} opacity=".5"/>' + shield(SHIELD, 4.5, "M108 127l15 15 27-31", 12) +
            f'<path d="M44 126c0 18 37 32 84 32s84-14 84-32" {orbit} opacity=".9" stroke-dasharray="46 400"/>')


def at_middle(inner):
    return f'<g transform="translate(0 -1)">{inner}</g>'


def svg(px=256, detail=None, square=True, private=False, size=None):
    detail = detail or level(px)
    edge, r = {"full": (8, 58), "medium": (4, 60), "small": (2, 62)}[detail]
    box = f'<rect x="{edge}" y="{edge}" width="{256 - 2 * edge}" height="{256 - 2 * edge}" rx="{r}" fill="url(#sq)"/>' if square else ""
    s = size or f'width="{px}" height="{px}" '
    return f'<svg xmlns="http://www.w3.org/2000/svg" {s}viewBox="0 0 256 256">{defs(private)}{box}{mark(detail)}</svg>\n'


DOC = ('<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 256 256">' + defs() +
       '<path d="M64 10h92l58 58v158a20 20 0 0 1-20 20H62a20 20 0 0 1-20-20V32a22 22 0 0 1 22-22z" fill="#fff" stroke="#b9c8e2" '
       'stroke-width="6"/><path d="M154 12v40a16 16 0 0 0 16 16h42" fill="#dfe9f9" stroke="#b9c8e2" stroke-width="6" '
       'stroke-linejoin="round"/>{inner}</svg>\n')


def document(px=256, label=""):
    """The picture of a web page or a PDF file in a file manager."""
    inner = f'<g transform="translate(70 104) scale(.455)"><rect x="4" y="4" width="248" height="248" rx="60" fill="url(#sq)"/>{mark("medium")}</g>'
    if label:
        inner = (f'<g transform="translate(84 72) scale(.36)"><rect x="4" y="4" width="248" height="248" rx="60" fill="url(#sq)"/>{mark("medium")}</g>'
                 '<rect x="22" y="172" width="212" height="58" rx="16" fill="#d3344a"/>'
                 '<g fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" transform="translate(76 184)">'
                 '<path d="M0 34V0h10a10 10 0 0 1 0 20H0M38 0v34h6a17 17 0 0 0 0-34zM82 34V0h21M82 17h17"/></g>')
    return DOC.format(px=px, inner=inner)


# The name in letters drawn here, so that no font is needed. The shield stands in front of it.
def wordmark(size="", fill="context-fill light-dark(#12244a, #f2f6ff)", tagline=False):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" {size}viewBox="0 0 {WIDTH} 64" fill="none" stroke="{fill}" stroke-width="5" '
            'stroke-linecap="round" stroke-linejoin="round">' + LETTERS + "</svg>\n")


def _word():
    """Thin, round letters on a 44-high line: capitals are 36 high, small letters 24."""
    x, out = 4, []

    def put(d, w, gap=7):
        nonlocal x
        out.append(f'<path transform="translate({x:g} 10)" d="{d}"/>')
        x += w + gap
    A = "M22 24a11 11 0 1 1-22 0 11 11 0 0 1 22 0zM22 12.500V36"
    S = "M15 15.500c-1.500-2-4-3-7-3-4 0-7 2-7 5.500 0 7.500 15 3.500 15 11.500 0 4-3.500 6.500-8 6.500-3.500 0-6.500-1.200-8-3.500"
    put("M0 0v36h9a18 18 0 0 0 0-36z", 27)                                   # D
    put(A, 22)
    put("M22 24a11 11 0 1 1-22 0 11 11 0 0 1 22 0zM22-1v37", 22)             # d
    put(S, 16)
    put("M20 0H0v36M0 17h16", 20)                                            # F
    put(A, 22)
    put("M0 12.500V36M0 21c0-5 3.500-8.500 8-8.500s7.500 3 7.500 8V36M15.500 21c0-5 3.500-8.500 8-8.500s7.500 3 7.500 8V36", 31, 22)  # m
    put("M0 0v36h13a10 10 0 0 0 0-20H0M0 0h11a8 8 0 0 1 0 16", 23)           # B
    put("M0 12.500V36M0 22c0-6 4-9.500 10-9.500", 10)                         # r
    put("M22 24.250a11 11.750 0 1 1-22 0 11 11.750 0 0 1 22 0z", 22)         # o
    put("M0 12.500 7.500 36 15 15l7.500 21L30 12.500", 30)                   # w
    put(S, 16)
    put("M1 24h21c0-7-4-11.500-10.500-11.500S0 17.500 0 24.250 5 36 11.500 36c4 0 7.500-1.500 9.500-4.500", 22)  # e
    put("M0 12.500V36M0 22c0-6 4-9.500 10-9.500", 10, 4)                      # r
    return x, "".join(out)


WIDTH, LETTERS = _word()
if __name__ == "__main__":
    print(WIDTH)
