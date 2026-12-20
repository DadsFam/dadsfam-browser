#!/usr/bin/env python3
"""The live Shield in a real browser: what it counts, what it shows, the switch for one site, and what it keeps.

    tests/screen.sh 1440x900 tests/test_shield.py ENGINE

ENGINE: an engine with the whole layer on it. The profile is a throwaway one. Nothing is fetched from the internet for the
test itself: every name on the test page points at a small web server on this computer (network.dns.localDomains).

Who blocks what on the test page, and how the test makes it happen:
  - uBlock Origin: two real advert addresses that its own lists (the ones in the add-on) block.
  - the engine's tracker lists: four made-up addresses, put on its lists for the test (urlclassifier test preferences).
    The real lists are left out, so nothing else is blocked by them while the test runs.
  - DNS blocking: one made-up name that the engine's resolver answers with 0.0.0.0, which is what AdsOff Shield's DNS
    answers for a blocked name. The test sets that answer in the engine's own resolver (native-dns-override); it does not
    talk to AdsOff Shield. What is tested is the counting of such an answer.
  - scam protection: the engine's own test address for a scam page (itisatrap.org/firefox/its-a-trap.html), which is on
    its built-in test list.
Two addresses on the page are not blocked by anyone, and must not be counted.
"""
import http.server
import json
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
T = tempfile.mkdtemp(prefix="dfb-shield-")
good, wrong = 0, []

GIF = bytes.fromhex("47494638396101000100800000ffffff00000021f90401000000002c00000000010001000002024401003b")


def ok(what, fine, more=""):
    global good
    print(("  ok    " if fine else "  WRONG ") + what + (f"   [{more}]" if more != "" and not fine else ""), flush=True)
    if fine:
        good += 1
    else:
        wrong.append(what)


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/page"):
            p = PORT
            body = f"""<!doctype html><meta charset=utf-8><title>Shield test page</title><h1>Shield test page</h1>
<img src="http://pagead2.googlesyndication.com:{p}/pagead/show_ads.gif" width=1 height=1>
<img src="http://ad.doubleclick.net:{p}/ddm/ad/banner.gif" width=1 height=1>
<img src="http://tracker.dfbtest.example:{p}/pixel.gif" width=1 height=1>
<script src="http://fp.dfbtest.example:{p}/fp.js"></script>
<script src="http://miner.dfbtest.example:{p}/m.js"></script>
<script src="http://social.dfbtest.example:{p}/like.js"></script>
<img src="http://blocked.dfbtest.example:{p}/a.gif" width=1 height=1>
<img src="http://cdn.dfbtest.example:{p}/ok.gif" width=1 height=1>
<script src="http://cdn.dfbtest.example:{p}/ok.js"></script>
<img src="/local.gif" width=1 height=1>""".encode()
            kind = "text/html; charset=utf-8"
        elif path == "/one-advert":
            body, kind = f'<!doctype html><title>one advert</title><img src="http://pagead2.googlesyndication.com:{PORT}/x.gif?{time.time()}">'.encode(), "text/html"
        elif path.endswith(".gif"):
            body, kind = GIF, "image/gif"
        elif path.endswith(".js"):
            body, kind = b"/* ok */", "text/javascript"
        else:
            body, kind = b"<!doctype html><title>a page</title><p>An ordinary page.", "text/html"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
PORT = web.server_address[1]
threading.Thread(target=web.serve_forever, daemon=True).start()
PAGE = f"http://127.0.0.1:{PORT}/page"
SCAM = f"http://itisatrap.org:{PORT}/firefox/its-a-trap.html"

# What the page must show: one line per blocked address. uBlock's two may be stopped by the tracker lists instead only if
# those had them, and they don't in this test; so the "who" is exact.
EXPECTED = {
    "pagead2.googlesyndication.com": ("advert", "uBlock Origin"),
    "ad.doubleclick.net": ("advert", "uBlock Origin"),
    "tracker.dfbtest.example": ("tracker", "Tracker blocking"),
    "fp.dfbtest.example": ("fingerprinter", "Tracker blocking"),
    "miner.dfbtest.example": ("cryptominer", "Tracker blocking"),
    "social.dfbtest.example": ("social", "Tracker blocking"),
    "blocked.dfbtest.example": ("advert", "AdsOff Shield"),
}
COUNTS = {"advert": 3, "tracker": 1, "social": 1, "fingerprinter": 1, "cryptominer": 1, "scam": 0}
TOTAL = sum(COUNTS.values())

HOSTS = ",".join(["pagead2.googlesyndication.com", "ad.doubleclick.net", "tracker.dfbtest.example", "fp.dfbtest.example",
                  "miner.dfbtest.example", "social.dfbtest.example", "cdn.dfbtest.example", "itisatrap.org"])
PREFS = {
    "network.dns.localDomains": HOSTS,
    "network.trr.excluded-domains": "dfbtest.example",
    # the engine's lists: only the test entries
    "urlclassifier.trackingTable": "moztest-track-simple",
    "urlclassifier.trackingAnnotationTable": "moztest-track-simple",
    "urlclassifier.trackingTable.testEntries": "tracker.dfbtest.example",
    "urlclassifier.features.fingerprinting.blacklistTables": "",
    "urlclassifier.features.fingerprinting.blacklistHosts": "fp.dfbtest.example",
    "urlclassifier.features.cryptomining.blacklistTables": "",
    "urlclassifier.features.cryptomining.blacklistHosts": "miner.dfbtest.example",
    "urlclassifier.features.socialtracking.blacklistTables": "",
    "urlclassifier.features.socialtracking.blacklistHosts": "social.dfbtest.example",
    "dom.security.https_only_mode": False,
    "browser.shell.checkDefaultBrowser": False,
}
ENV = {"HOME": T, "XDG_DATA_HOME": T + "/data", "XDG_CACHE_HOME": T + "/cache"}
PROFILE = T + "/profile"

LIB = """
const { blocked } = ChromeUtils.importESModule("resource://dadsfam/ui/blocked.sys.mjs");
const { DadsFam } = ChromeUtils.importESModule("resource://dadsfam/ui/boot.sys.mjs");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const go = async (win, url) => { win.gBrowser.selectedBrowser.loadURI(Services.io.newURI(url), { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() }); };
const sum = c => Object.values(c || {}).reduce((a, b) => a + b, 0);
"""


def start():
    return Browser(ENGINE, PROFILE, env=ENV, log=T + "/log", prefs=PREFS)


def ajs(b, script, *args, timeout=60000):
    return b.ajs(LIB + script, *args, timeout=timeout)


def page_after(b, url, want, seconds=20, win="window"):
    """Load url and wait until the page's record holds `want` blocked things (or the time is up). Returns the record."""
    return ajs(b, f"""
      const win = {win};
      await go(win, arguments[0]);
      const end = Date.now() + arguments[2] * 1000;
      let p = null;
      await sleep(400);
      while (Date.now() < end) {{
        p = blocked.page(win.gBrowser.selectedBrowser);
        if (win.gBrowser.selectedBrowser.currentURI.spec.startsWith(arguments[0].split("?")[0]) && p && p.total >= arguments[1]) break;
        await sleep(200);
      }}
      await sleep(1500);          // anything counted twice would show up now
      p = blocked.page(win.gBrowser.selectedBrowser);
      return p && {{ total: p.total, counts: p.counts, danger: p.danger, entries: p.entries.map(e => ({{ host: e.host, kind: e.kind, who: e.who, url: e.url }})) }};
    """, url, want, seconds, timeout=(seconds + 10) * 1000)


b = start()
try:
    b.wait("return typeof gBrowserInit != 'undefined' && gBrowserInit.delayedStartupFinished", 90)
    b.wait("return !!WebExtensionPolicy.getByID('uBlock0@raymondhill.net')?.active", 120)
    b.js("""Cc["@mozilla.org/network/native-dns-override;1"].getService(Ci.nsINativeDNSResolverOverride).addIPOverride("blocked.dfbtest.example", "0.0.0.0");""")

    # uBlock needs a moment to read its lists the first time. Wait until it blocks the one advert, then start from zero.
    ready = False
    for _ in range(40):
        p = page_after(b, f"http://127.0.0.1:{PORT}/one-advert?{time.time()}", 1, seconds=3)
        if p and p["total"] >= 1:
            ready = True
            break
    ok("uBlock Origin is blocking (its own lists are loaded)", ready)
    ajs(b, "await blocked.clear();")
    ok("the numbers start from zero", ajs(b, "const n = await blocked.numbers(); return sum(n.today) + sum(n.week);") == 0)

    # ---- one load of the test page ----
    p = page_after(b, PAGE, TOTAL)
    ok(f"the page's count is exactly what was blocked ({TOTAL})", p and p["total"] == TOTAL, p and p["total"])
    ok("counted by kind", p and p["counts"] == COUNTS, p and p["counts"])
    seen = {e["host"]: (e["kind"], e["who"]) for e in (p or {}).get("entries", [])}
    ok("every blocked address is on the list once, with its kind and who blocked it", seen == EXPECTED and len(p["entries"]) == len(EXPECTED), json.dumps(seen))
    ok("the addresses that nobody blocked aren't counted", not any(h in seen for h in ("cdn.dfbtest.example", "127.0.0.1")))
    ok("no danger on an ordinary page", p and p["danger"] is False)

    badge = ajs(b, "return DadsFam.parts.address.badgeNow(window);")
    ok("the badge shows the page's count", badge and badge["count"] == str(TOTAL), badge)
    ok("the badge is in the 'blocked' colours", badge and badge["level"] == "blocked", badge)
    ok("the badge says in words what it stopped", badge and f"stopped {TOTAL} things" in (badge["words"] or ""), badge)

    panel = ajs(b, """document.getElementById("dadsfam-shield-badge").click(); await sleep(1200);
      const out = DadsFam.parts.shield.panelNow(window); return out;""")
    ok("the badge opens the Shield panel", panel and panel["open"], panel)
    ok("the panel counts match the page", panel and panel["counts"] == COUNTS, panel and panel["counts"])
    plist = {}
    for r in (panel or {}).get("list", []):
        host = r["url"].split("//")[-1].split("/")[0].split(":")[0].replace("www.", "")
        plist[host] = (r["kind"], r["who"])
    ok("the panel's live list is exactly the blocked addresses", plist == EXPECTED, json.dumps(plist))
    ok("the panel says Shield is on for this site", panel and panel["site"] == "true", panel and panel["site"])
    ajs(b, "document.getElementById('dadsfam-shield-panel')?.hidePopup(); await sleep(300);")

    n = ajs(b, "return (await blocked.numbers()).today;")
    ok("today's numbers have the page in them", n == COUNTS, n)

    # ---- the same page again: a new page, counted again; today adds up ----
    p = page_after(b, PAGE, TOTAL)
    ok("loading the page again counts it again, from zero", p and p["total"] == TOTAL, p and p["total"])
    n = ajs(b, "return (await blocked.numbers()).today;")
    ok("today adds both loads", n == {k: 2 * v for k, v in COUNTS.items()}, n)

    # ---- Shield off for this site, then on again ----
    state = ajs(b, """const br = gBrowser.selectedBrowser; await blocked.setSite(br, true); await sleep(600);
      return await blocked.siteState(br, true);""")
    ok("turning Shield off for the site takes it off uBlock and the tracker lists", state and state["off"] and state["engine"] and state["ubo"] is True, state)
    p = page_after(b, PAGE, 1, seconds=8)
    ok("with Shield off, only DNS blocking still stops something (it can't be turned off for one site)",
       p and p["total"] == 1 and [e["host"] for e in p["entries"]] == ["blocked.dfbtest.example"], p)
    off_badge = ajs(b, "return DadsFam.parts.address.badgeNow(window);")
    ok("the badge says Shield is off here", off_badge and off_badge["level"] == "off", off_badge)
    panel = ajs(b, """document.getElementById("dadsfam-shield-badge").click(); await sleep(1200);
      const out = DadsFam.parts.shield.panelNow(window); document.getElementById('dadsfam-shield-panel')?.hidePopup(); await sleep(300); return out;""")
    ok("the panel's switch shows off", panel and panel["site"] == "false", panel and panel["site"])
    state = ajs(b, """const br = gBrowser.selectedBrowser; await blocked.setSite(br, false); await sleep(600);
      return await blocked.siteState(br, true);""")
    ok("turning it on again puts it back on both", state and not state["off"] and not state["engine"] and state["ubo"] is False, state)
    p = page_after(b, PAGE, TOTAL)
    ok("with Shield on again, everything is blocked again", p and p["total"] == TOTAL and p["counts"] == COUNTS, p and p["counts"])

    # ---- a scam page: the page itself is stopped, and the badge turns red ----
    p = page_after(b, SCAM, 1, seconds=15)
    ok("a scam page is counted as a scam site", p and p["counts"]["scam"] == 1 and p["total"] == 1, p)
    ok("…and marked as danger", p and p["danger"] is True, p)
    badge = ajs(b, "await sleep(400); return DadsFam.parts.address.badgeNow(window);")
    ok("the badge is red on the scam warning", badge and badge["level"] == "danger", badge)
    ok("the scam stop is named Scam protection", p and p["entries"] and p["entries"][0]["who"] == "Scam protection", p and p["entries"])

    # ---- a private window: shown live, never written down ----
    before = ajs(b, "return (await blocked.numbers()).today;")
    pw = ajs(b, """const w = OpenBrowserWindow({ private: true }); await new Promise(r => w.addEventListener("load", r, { once: true }));
      await sleep(2500); globalThis.dfTestPrivate = w; return w.document.documentElement.getAttribute("privatebrowsingmode");""")
    ok("a private window opens", pw == "temporary", pw)
    p = page_after(b, PAGE, TOTAL, win="globalThis.dfTestPrivate")
    ok("a private window shows what was blocked on its page", p and p["total"] == TOTAL, p and [(e["host"], e["who"]) for e in p["entries"]])
    after = ajs(b, "return (await blocked.numbers()).today;")
    ok("…but nothing of it is written down", after == before, [before, after])
    ajs(b, "globalThis.dfTestPrivate.close(); await sleep(800);")

    # ---- the start page and the report ----
    want = sum(after.values())
    shown = ajs(b, """await go(window, "resource://dadsfam/index.html"); await sleep(2500);
      const bc = gBrowser.selectedBrowser.browsingContext; return gBrowser.selectedBrowser.currentURI.spec;""")
    b.content()
    try:
        t = None
        for _ in range(30):
            t = b.js("const e = document.getElementById('blocked-today'); return e && !e.hidden ? e.querySelector('b').textContent : null;")
            if t:
                break
            time.sleep(.2)
    finally:
        b.chrome()
    ok("the start page shows today's number", t is not None and t.replace(",", "").replace("\u00a0", "").replace(" ", "") == str(want), [t, want])
    ajs(b, """await go(window, "resource://dadsfam/shield.html"); await sleep(2500);""")
    b.content()
    try:
        k = None
        for _ in range(30):
            k = b.js("const e = document.getElementById('k-today'); return e ? e.textContent : null;")
            if k and k != "–":
                break
            time.sleep(.2)
        bars = b.js("return document.querySelectorAll('#chart rect.hit').length;")
    finally:
        b.chrome()
    ok("the report shows today's number", k is not None and k.replace(",", "").replace("\u00a0", "").replace(" ", "") == str(want), [k, want])
    ok("the report's chart has a column for each of the last 30 days", bars == 30, bars)

    # ---- what is kept, and nothing more ----
    ajs(b, "await blocked.flush();")
    stored = json.load(open(os.path.join(PROFILE, "dadsfam-shield.json")))
    ok("the numbers are in the profile, by day and kind", stored.get("v") == 1 and sum(stored["days"].get(next(iter(stored["days"]), ""), {}).values()) == want, stored.get("days"))
    text = json.dumps(stored)
    ok("only addresses are kept, no pages you visited", "127.0.0.1" not in text and "its-a-trap" not in text and "itisatrap" in text, text[:300])
finally:
    b.quit()

# ---- after a restart ----
b = start()
try:
    b.wait("return typeof gBrowserInit != 'undefined' && gBrowserInit.delayedStartupFinished", 90)
    n = ajs(b, "return (await blocked.numbers()).today;")
    ok("the numbers are still there after a restart", sum(n.values()) == want, [n, want])
    rep = ajs(b, "const r = await blocked.report(30); return { days: r.days.length, hosts: r.hosts.length, today: sum(r.today) };")
    ok("the report has 30 days and this week's addresses", rep["days"] == 30 and rep["hosts"] == len(EXPECTED) + 1 and rep["today"] == want, rep)
    ajs(b, """Services.obs.notifyObservers(null, "browser:purge-session-history"); await sleep(800);""")
    rep = ajs(b, "const r = await blocked.report(30); return { hosts: r.hosts.length, today: sum(r.today) };")
    ok("clearing history clears the addresses, and keeps the numbers", rep["hosts"] == 0 and rep["today"] == want, rep)
    errs = [e for e in b.errors() if "dadsfam" in e.lower()]
    ok("no errors from our code in the Browser Console", not errs, errs[:3])
finally:
    b.quit()

shutil.rmtree(T, ignore_errors=True)
print(f"\n{good} right, {len(wrong)} wrong")
sys.exit(1 if wrong else 0)
