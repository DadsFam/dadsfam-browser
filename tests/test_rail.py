#!/usr/bin/env python3
"""Every button on the rail, pressed the way people press it: a real click of the mouse, and Enter or Space.

    tests/test_rail.py ENGINE [--wayland]

ENGINE is an engine folder that has our layer in it (a copy: the test only ever uses a throwaway profile). The clicks go
through the engine's own event handling (windowUtils.sendMouseEvent / sendKeyEvent), the same path as a real mouse, so
a button whose handler sits somewhere the click never reaches fails here. That was the Downloads button in 2.0.0.
"""
import os
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import Browser  # noqa: E402

ENGINE = sys.argv[1]
WAYLAND = "--wayland" in sys.argv
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("ok    " if ok else "WRONG ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


PAGE = "data:text/html;charset=utf-8,<!doctype html><title>A page</title><h1>A page</h1>"

CLICK = """
const [id, button] = arguments;
const el = document.getElementById(id);
if (!el) return "no such button";
const r = el.getBoundingClientRect();
if (!r.width || !r.height) return "not visible";
const x = r.left + r.width / 2, y = r.top + r.height / 2;
const send = (type, buttons) => {
  if (typeof window.synthesizeMouseEvent == "function") {
    window.synthesizeMouseEvent(type, x, y, { button: button || 0, buttons, clickCount: type == "mousemove" ? 0 : 1, modifiers: 0,
      inputSource: MouseEvent.MOZ_SOURCE_MOUSE }, { isDOMEventSynthesized: true, isWidgetEventSynthesized: false, isAsyncEnabled: false });
  } else {
    window.windowUtils.sendMouseEvent(type, x, y, button || 0, type == "mousemove" ? 0 : 1, 0);
  }
};
send("mousemove", 0);
send("mousedown", 1);
send("mouseup", 0);
return "";
"""

KEY = """
const [id, key] = arguments;
const el = document.getElementById(id);
el.focus();
if (document.activeElement != el) return "can't get the keyboard there";
const tip = Cc["@mozilla.org/text-input-processor;1"].createInstance(Ci.nsITextInputProcessor);
if (!tip.beginInputTransactionForTests(window)) return "no keyboard for tests";
const e = new KeyboardEvent("", key == " " ? { key: " ", code: "Space", keyCode: KeyboardEvent.DOM_VK_SPACE }
                                           : { key: "Enter", code: "Enter", keyCode: KeyboardEvent.DOM_VK_RETURN });
tip.keydown(e);
tip.keyup(e);
return "";
"""

PANEL_STATE = "return document.getElementById(arguments[0])?.state || 'none';"

# Where a pop-up's visible card is: [its left edge, the rail's right edge, width, height]. A panel's own box is bigger than
# the card, because it holds the room for the shadow too.
BOX = """
const p = document.getElementById(arguments[0]), r = document.getElementById("dadsfam-rail").getBoundingClientRect();
const card = p.shadowRoot?.querySelector("[part~=content]") || p;
const c = card.getBoundingClientRect();
return [Math.round(c.left), Math.round(r.right), Math.round(c.width), Math.round(c.height)];
"""


def wait_for(b, script, want, args=(), timeout=6):
    end = time.time() + timeout
    got = None
    while time.time() < end:
        got = b.js(script, *args)
        if got == want:
            return True, got
        time.sleep(0.1)
    return False, got


def close_popups(b):
    b.js("""for (const p of document.querySelectorAll("panel, menupopup")) if (p.state == "open" || p.state == "showing") p.hidePopup();
            try { SidebarController.hide(); } catch (e) {}""")
    time.sleep(0.4)


def main():
    tmp = tempfile.mkdtemp(prefix="dfb-rail-")
    env = {"HOME": tmp, "XDG_CACHE_HOME": tmp + "/cache", "XDG_DATA_HOME": tmp + "/data"}
    if WAYLAND:
        env.update({"MOZ_ENABLE_WAYLAND": "1", "GDK_BACKEND": "wayland"})
    b = Browser(ENGINE, os.path.join(tmp, "profile"), size=(1300, 820), env=env,
                prefs={"browser.shell.checkDefaultBrowser": False, "browser.startup.homepage_override.mstone": "ignore"})
    try:
        b.wait("return document.documentElement.hasAttribute('dadsfam-ready')", 40)
        time.sleep(1.5)
        print("window:", b.js("return [Services.appinfo.version, document.documentElement.getAttribute('dadsfam-rail'), "
                              "Services.env.get('WAYLAND_DISPLAY') ? 'wayland' : 'x11', window.windowUtils.isWayland?.toString?.() || '']"))
        rail = b.js("return [...document.getElementById('dadsfam-rail-items').children].map(e => e.id)")
        print("on the rail:", rail)

        # ---- Downloads: the engine's own button, its panel opens beside the rail ----
        for how in ("mouse", "Enter", "Space"):
            close_popups(b)
            why = b.js(CLICK, "downloads-button") if how == "mouse" else b.js(KEY, "downloads-button", " " if how == "Space" else "Enter")
            ok, state = wait_for(b, PANEL_STATE, "open", ("downloadsPanel",))
            check(f"Downloads on the rail opens its panel ({how})", ok and not why, why or f"panel is {state}")
            if ok:
                where = b.js(BOX, "downloadsPanel")
                check(f"its panel stands beside the rail, not over it ({how})", where[0] >= where[1] and where[2] > 100 and where[3] > 50, str(where))
        # the empty list says so, and "Show all downloads" opens the list of all downloads
        close_popups(b)
        b.js(CLICK, "downloads-button")
        wait_for(b, PANEL_STATE, "open", ("downloadsPanel",))
        words = b.js("""const p = document.getElementById("downloadsPanel"); return [...p.querySelectorAll("description, label, button, .downloadsPanelFooterButton")]
                        .filter(e => e.getBoundingClientRect().height).map(e => (e.textContent || e.getAttribute("label") || "").trim()).filter(Boolean).join(" | ");""")
        print("panel says:", words)
        check("the empty panel offers all downloads", "download" in words.lower(), words)
        opened = b.ajs("""
            const before = gBrowser.tabs.length;
            const all = document.getElementById("downloadsHistory");
            if (!all) return "no button";
            all.doCommand ? all.doCommand() : all.click();
            for (let i = 0; i < 40; i++) {
              await new Promise(r => setTimeout(r, 150));
              const lib = Services.wm.getMostRecentWindow("Places:Organizer");
              if (lib) { lib.close(); return "library"; }
              if (gBrowser.currentURI.spec.startsWith("about:downloads")) return "tab";
            }
            return "nothing";""")
        check("Show all downloads opens them", opened in ("library", "tab"), opened)
        if b.js("return gBrowser.currentURI.spec.startsWith('about:downloads')"):
            b.js("gBrowser.removeCurrentTab()")

        # ---- Home ----
        close_popups(b)
        b.go(PAGE, 8)
        why = b.js(CLICK, "home-button")
        ok, at = wait_for(b, "return gBrowser.currentURI.spec.split('?')[0]", "resource://dadsfam/index.html")
        check("Home on the rail opens the start page (mouse)", ok and not why, why or at)
        b.go(PAGE, 8)
        why = b.js(KEY, "home-button", "Enter")
        ok, at = wait_for(b, "return gBrowser.currentURI.spec.split('?')[0]", "resource://dadsfam/index.html")
        check("Home on the rail opens the start page (Enter)", ok and not why, why or at)

        # ---- our own buttons ----
        for bid, panel in (("dadsfam-shield-button", "dadsfam-shield-panel"), ("dadsfam-passwords-button", "dadsfam-passwords-panel")):
            close_popups(b)
            why = b.js(CLICK, bid)
            ok, state = wait_for(b, PANEL_STATE, "open", (panel,))
            check(f"{bid} opens its panel (mouse)", ok and not why, why or state)
            if ok:
                where = b.js(BOX, panel)
                check(f"{bid}: its panel stands beside the rail", where[0] >= where[1] and where[2] > 100, str(where))
        for bid, side in (("dadsfam-bookmarks-button", "viewBookmarksSidebar"), ("dadsfam-history-button", "viewHistorySidebar")):
            close_popups(b)
            why = b.js(CLICK, bid)
            ok, state = wait_for(b, "return SidebarController.isOpen ? SidebarController.currentID : ''", side)
            check(f"{bid} shows its list beside the page (mouse)", ok and not why, why or state)
            b.js(CLICK, bid)
            ok, state = wait_for(b, "return SidebarController.isOpen ? SidebarController.currentID : ''", "")
            check(f"{bid} hides it again on a second click", ok, state)
        close_popups(b)
        why = b.js(CLICK, "preferences-button")
        ok, at = wait_for(b, "return gBrowser.currentURI.spec.split('#')[0]", "about:preferences")
        check("Settings on the rail opens Settings (mouse)", ok and not why, why or at)
        close_popups(b)
        why = b.js(CLICK, "PanelUI-menu-button")
        ok, state = wait_for(b, PANEL_STATE, "open", ("dadsfam-menu",))
        check("the logo opens our menu (mouse)", ok and not why, why or state)
        close_popups(b)

        # ---- the rail hidden: the logo moves to the start of the top row and still opens the menu; back again after ----
        for look in ("hidden", "icons", "labels"):
            b.js("Services.prefs.setStringPref('dadsfam.rail', arguments[0])", look)
            time.sleep(0.6)
            where = b.js("""const m = document.getElementById("PanelUI-button"), r = m.getBoundingClientRect();
                            return [m.parentNode.id, Math.round(r.width), Math.round(document.getElementById("dadsfam-rail").getBoundingClientRect().width)];""")
            want = "nav-bar" if look == "hidden" else "dadsfam-rail"
            check(f"rail '{look}': the logo is in {want} and visible", where[0] == want and where[1] > 20, str(where))
            if look == "hidden":
                check("rail hidden: the rail takes no room", where[2] == 0, str(where))
                st = b.js("const { DadsFam } = ChromeUtils.importESModule('resource://dadsfam/ui/boot.sys.mjs'); return DadsFam.selfTest();")
                check("rail hidden: the start check still finds everything", st.get("ok"), str(st))
            close_popups(b)
            why = b.js(CLICK, "PanelUI-menu-button")
            ok, state = wait_for(b, PANEL_STATE, "open", ("dadsfam-menu",))
            check(f"rail '{look}': the logo opens our menu", ok and not why, why or state)
            close_popups(b)
        b.js("Services.prefs.clearUserPref('dadsfam.rail')")
        time.sleep(0.4)

        # ---- an engine button that somebody drags onto the rail, and away again ----
        for wid, panel in (("library-button", "customizationui-widget-panel"), ("alltabs-button", "customizationui-widget-panel")):
            placed = b.js("""const [id] = arguments; const was = CustomizableUI.getPlacementOfWidget(id);
                             CustomizableUI.addWidgetToArea(id, "dadsfam-rail"); return was ? was.area : "palette";""", wid)
            time.sleep(0.6)
            why = b.js(CLICK, wid)
            ok, state = wait_for(b, PANEL_STATE, "open", (panel,))
            check(f"{wid}, dragged onto the rail, opens its panel", ok and not why, why or str(state))
            close_popups(b)
            b.js("""const [id, area] = arguments; if (area == "palette") CustomizableUI.removeWidgetFromArea(id); else CustomizableUI.addWidgetToArea(id, area);""", wid, placed)
            time.sleep(0.4)

        errors = [e for e in b.errors() if "DadsFam" in e]
        check("nothing of ours complained", not errors, "; ".join(errors)[:1500])
    finally:
        b.quit()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{results.count(True)} of {len(results)} right")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
