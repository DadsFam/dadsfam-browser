#!/usr/bin/env python3
"""Our start page and welcome page in a real browser: the search box, the tiles, light and dark, and who may ask what.

    tests/screen.sh 1440x900 tests/test_start_page.py ENGINE

ENGINE: an engine with the whole layer on it. The profile is a throwaway one. No page is fetched from the internet: the search
is only followed as far as the address that the browser is about to open.
"""
import http.server
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from marionette import Browser, BrowserError  # noqa: E402

ENGINE = os.path.abspath(sys.argv[1])
T = tempfile.mkdtemp(prefix="dfb-start-")
START, WELCOME = "resource://dadsfam/index.html", "resource://dadsfam/welcome.html"
good, wrong = 0, []


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more != "" and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


class Pages(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<!doctype html><title>a page</title><p>An ordinary page.")


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
threading.Thread(target=web.serve_forever, daemon=True).start()
SITE = f"http://127.0.0.1:{web.server_address[1]}/"

b = Browser(ENGINE, T + "/profile", env={"HOME": T, "XDG_DATA_HOME": T + "/data", "XDG_CACHE_HOME": T + "/cache"}, log=T + "/log")


def page(script, *args):
    """Run script in the page itself."""
    b.content()
    try:
        return b.js(script, *args)
    finally:
        b.chrome()


def until(script, *args, seconds=8):
    end = time.time() + seconds
    while True:
        v = page(script, *args)
        if v or time.time() > end:
            return v
        time.sleep(.15)


def press(ids):
    page("document.querySelector(arguments[0]).click()", ids)
    time.sleep(.4)


NAMES = "return [...document.querySelectorAll('#tiles .name')].map(e => e.textContent)"
try:
    b.wait("return typeof gBrowserInit != 'undefined' && gBrowserInit.delayedStartupFinished", 60)
    time.sleep(1.5)

    print("tiles")
    b.go(START, 6)
    first = until("const l = document.querySelectorAll('#tiles a.tile'); return l.length && [...l].map(a => a.href)")
    ok("there are sites to begin with", first and len(first) >= 6 and all(u.startswith("https://") for u in first), first)
    press("#edit")
    press("#tiles .add")
    ok("the box to add one opens", page("return document.getElementById('editor').open"))
    page("document.getElementById('tile-url').value = 'just words'")
    press("#save")
    ok("words that aren't an address are explained, and the box stays", page("return document.getElementById('editor').open && document.getElementById('editor-error').textContent").startswith("That doesn't look like"))
    page("document.getElementById('tile-url').value = 'javascript:alert(1)'")
    press("#save")
    ok("a script is no address either", page("return document.getElementById('editor').open && !!document.getElementById('editor-error').textContent"))
    page("document.getElementById('tile-url').value = 'tea.example.co.za/rooibos'; document.getElementById('tile-title').value = '<b>Tea</b>'")
    press("#save")
    ok("a good one is added, and its name stays plain text", page(NAMES)[-2] == "<b>Tea</b>" and page("return document.querySelectorAll('#tiles b').length") == 0, page(NAMES))
    n = len(first)
    press(f"#tiles li:nth-child({n + 1}) button")
    press("#earlier")
    ok("it moves forward", page(NAMES)[n - 1] == "<b>Tea</b>", page(NAMES))
    press("#edit")
    b.go("about:blank", 3)
    b.go(START, 6)
    kept = until("const l = document.querySelectorAll('#tiles a.tile'); return l.length && [...l].map(a => a.href)")
    ok("it is still there afterwards", kept and kept[n - 1] == "https://tea.example.co.za/rooibos" and len(kept) == n + 1, kept)
    press("#edit")
    press(f"#tiles li:nth-child({n}) button")
    press("#remove")
    ok("it can be removed", "<b>Tea</b>" not in page(NAMES) and len(page(NAMES)) == n + 1, page(NAMES))
    for _ in range(n):
        press("#tiles li:first-child button")
        press("#remove")
    ok("even all of them", page(NAMES) == ["Add a site"], page(NAMES))
    press("#reset")
    press("#edit")
    ok("and start over brings the first ones back", page("return [...document.querySelectorAll('#tiles a.tile')].map(a => a.href)") == first)

    print("search")
    b.js("""globalThis.dfAsked = []; globalThis.dfWatch = { QueryInterface: ChromeUtils.generateQI(["nsIObserver"]),
            observe(s) { s.QueryInterface(Ci.nsIHttpChannel); if (s.isMainDocumentChannel) { dfAsked.push(s.URI.spec); s.cancel(Cr.NS_BINDING_ABORTED); } } };
            Services.obs.addObserver(dfWatch, "http-on-modify-request");""")

    def search(text):
        b.js("dfAsked.length = 0")
        b.go(START, 5)
        until("return document.querySelectorAll('#tiles a.tile').length")
        page("document.getElementById('q').value = arguments[0]; document.getElementById('search').requestSubmit()", text)
        for _ in range(40):
            got = b.js("return dfAsked")
            if got:
                break
            time.sleep(.1)
        return got

    ok("an address opens", (search("example.com") or [""])[0] in ("http://example.com/", "https://example.com/"), b.js("return dfAsked"))
    words = search("rooibos tea & milk")
    ok("words are looked up with the chosen search engine", bool(words) and "rooibos" in words[0] and "milk" in words[0] and "duckduckgo" in words[0], words)
    script = search("javascript:alert(document.domain)")
    ok("a script isn't run, it is looked up or left", not script or "duckduckgo" in script[0], script)
    local = search("file:///etc/passwd")
    ok("a file on this computer can't be opened from here", b.js("return gBrowser.currentURI.spec").split("?")[0] == START or (local and "duckduckgo" in local[0]), (local, b.js("return gBrowser.currentURI.spec")))
    b.js("""Services.obs.removeObserver(dfWatch, "http-on-modify-request")""")

    print("the welcome page")
    b.go(WELCOME, 6)
    LOOK = "return [Services.prefs.getStringPref('extensions.activeThemeID', ''), matchMedia('(prefers-color-scheme: dark)').matches, document.documentElement.hasAttribute('lwtheme')]"
    seen = {}
    for mode in ("dark", "light", "auto"):
        press(f"[data-look={mode}]")
        time.sleep(1.2)
        seen[mode] = (b.js(LOOK), page("return document.querySelector('[aria-checked=true]').dataset.look"), page("return matchMedia('(prefers-color-scheme: dark)').matches"))
    ok("dark is dark, in the window and in the page", seen["dark"][0][1] is True and seen["dark"][1] == "dark" and seen["dark"][2] is True, seen)
    ok("light is light", seen["light"][0][1] is False and seen["light"][1] == "light" and seen["light"][2] is False, seen)
    ok("automatic follows the computer", seen["auto"][1] == "auto", seen)
    page("document.querySelector('[data-look=auto]').focus(); document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))")
    time.sleep(1)
    ok("the arrow keys work too", page("return [document.activeElement.dataset.look, document.querySelector('[aria-checked=true]').dataset.look]") == ["dark", "dark"])
    press("[data-look=auto]")

    # (the search box asked for a script and a file above: those two were refused, and that is written down)
    said = [e for e in b.errors() if "terminated by timeout" not in e and "not a web address" not in e]
    ok("nothing of ours complained", not said, said)

    print("who may ask")
    ASK = "document.dispatchEvent(new CustomEvent('DadsFam:Ask', { bubbles: true, detail: { what: 'tiles', with: [{ title: 'x', url: 'https://x.example/' }] } }))"
    before = b.ajs("return (await ChromeUtils.importESModule('resource://dadsfam/ui/tiles.sys.mjs').tiles.list()).map(t => t.url)")
    b.go(SITE, 6)
    page(ASK)
    time.sleep(.6)
    ok("an ordinary page gets nowhere", b.ajs("return (await ChromeUtils.importESModule('resource://dadsfam/ui/tiles.sys.mjs').tiles.list()).map(t => t.url)") == before)
    said = b.ajs("""try { gBrowser.selectedBrowser.browsingContext.currentWindowGlobal.getActor("DadsFam"); return "there"; } catch (e) { return String(e.name || e); }""")
    ok("it isn't even given our helper", said != "there", said)
    page("const f = document.createElement('iframe'); f.src = arguments[0]; document.body.append(f);", START)
    time.sleep(1.5)
    ok("and it can't put our page in a frame of its own", page("return (d => !d || !d.getElementById('tiles'))(document.querySelector('iframe').contentDocument)") and not b.ajs(
        "return gBrowser.selectedBrowser.browsingContext.children.some(c => c.currentWindowGlobal?.documentURI?.spec.startsWith('resource://dadsfam/'))"))
    b.go(START, 6)
    until("return document.querySelectorAll('#tiles a.tile').length")
    ASKED = """const [what, value] = arguments, a = gBrowser.selectedBrowser.browsingContext.currentWindowGlobal.getActor("DadsFam");
               try { return JSON.stringify(await a.receiveMessage({ name: "Ask", data: { what, with: value } })); } catch (e) { return "refused"; }"""
    ok("a tile never holds a script, not even when our own page sends it", "javascript" not in b.ajs(ASKED, "tiles", [{"title": "x", "url": "javascript:alert(1)"}]))
    b.ajs(ASKED, "tiles-reset", None)
    for what, value in (("open", "constructor"), ("hide", "everything"), ("look", "blue"), ("nonsense", None), ("constructor", None)):
        r = b.ajs(ASKED, what, value)
        ok(f"our own page is refused what isn't on the list: {what}, {value}", r == "refused", r)
    print("Shield")
    lines = b.ajs("""
      const { shield } = ChromeUtils.importESModule("resource://dadsfam/ui/shield.sys.mjs");
      const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
      const on = async () => (await AddonManager.getAddonByID("uBlock0@raymondhill.net"))?.isActive;
      for (let i = 0; i < 40 && !(await on()); i++) await new Promise(r => setTimeout(r, 500));
      if (!(await on())) return null;
      await shield.check();
      // as if the last look had been before uBlock arrived, like at the very first start
      Object.assign(shield.state.rows.find(r => r.title == "uBlock Origin"), { state: "warn", text: "an old answer" });
      document.getElementById("dadsfam-shield-button").doCommand();
      await new Promise(r => setTimeout(r, 1500));
      return [...document.querySelectorAll("#dadsfam-shield-panel .df-row")].map(r => r.querySelector(".df-row-title").textContent + ": " + r.querySelector(".df-row-text").textContent);""")
    if lines is None:
        print("  not tried: uBlock didn't arrive (no internet?)")
    else:
        ok("the panel says what is true now, not what was true at the last look", "uBlock Origin: On in every tab" in lines and len(lines) == 7, lines)
    b.quit()
finally:
    if b.proc.poll() is None:
        b.proc.kill()
        b.proc.wait()
    shutil.rmtree(T, ignore_errors=True)
print(f"\n{good} fine, {len(wrong)} wrong" + "".join(f"\n  - {w}" for w in wrong))
sys.exit(bool(wrong))
