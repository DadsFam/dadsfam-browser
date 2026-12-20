"""Turns art/menu-icons.map into the stylesheet that puts our icons beside menu items. Used by build_layer.py."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAD = '''/* Made by tools/make_menus.py from art/menu-icons.map. This Source Code Form is subject to the terms of the Mozilla
 * Public License, v. 2.0: https://mozilla.org/MPL/2.0/ */

'''


def selector(key):
    name = re.sub(r"([:.])", r"\\\1", key[1:])
    return {"#": f"#{name}", "^": f'[id^="{key[1:]}"]', "@": f'[data-l10n-id="{key[1:]}"]', "!": f'[command="{key[1:]}"]'}[key[0]]


def read():
    menus, icons = [], {}
    with open(os.path.join(ROOT, "art", "menu-icons.map"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            icon, keys = line.split(":", 1)
            if icon == "menus":
                menus += keys.split()
            else:
                icons.setdefault(icon, []).extend(keys.split())
    return menus, icons


def css(known):
    menus, icons = read()
    unknown = set(icons) - set(known)
    if unknown:
        raise SystemExit(f"art/menu-icons.map: no icon called {', '.join(sorted(unknown))}")
    own = ", ".join("#" + m for m in menus)
    out = [HEAD, f":is({own}) > :is(menu, menuitem):not([type]) > .menu-icon {{ display: revert !important; visibility: hidden; }}\n"]
    for icon, keys in icons.items():
        where = ", ".join(selector(k) for k in keys)
        out.append(f'menupopup > :is({where}):not([image], [checked]) {{ --menuitem-icon: url("resource://dadsfam/icons/{icon}.svg") !important; '
                   "> .menu-icon { display: revert !important; visibility: inherit !important; appearance: none !important; "
                   "content: var(--menuitem-icon) !important; } }\n")
    return "".join(out)
