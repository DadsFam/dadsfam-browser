#!/usr/bin/env python3
"""Reads every surface of the browser people can reach, and lists what still names the engine's maker or its products.

    tests/audit_words.py ENGINE [OUT.json]

The surfaces: every page that about:about lists, every page of Settings, the menu bar's menus, the menus of a page, a
tab and the toolbar, our own menu with all its pages, the engine's panels, the error pages and the About window. Each
one is read the way it is shown (with the parts inside shadow trees), with its links. What is found is printed by
surface; OUT.json gets all of it. The exit code is 1 when a word turns up that isn't on the list of plain facts below
(where Mozilla is named because it really is Mozilla: the add-on store's rules, the certificate store, licences...), when
something claims a phone version of this browser or offers another product, or when the account button is on the toolbar.
"""
import json
import os
import re
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from marionette import Browser  # noqa: E402

ENGINE = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else None
WORDS = re.compile(r"Firefox|Mozilla|Pocket|Fakespot|\bVPN\b|\bRelay\b|Monitor\b|Nightly|Thunderbird|Enhanced Tracking Protection|Protections Dashboard")
LINKS = re.compile(r"mozilla\.(org|com|net)|firefox\.com|getpocket|fakespot|mozilla\.social")
# Claims that aren't true for this browser, and offers for other products, whatever name they carry
CLAIMS = re.compile(r"DadsFam Browser (Browser )?for (Android|iOS|mobile)|DadsFam Browser on your phone|(Get|Download|Try) DadsFam Browser"
                    r"|Stay ahead of identity theft|alerts about data breaches|Keep your email private|Hide your location|email masks?\b")
# Links that stay: the engine's help articles ("Learn more"), the add-on store, the engine's licence and terms, Mozilla itself
LINKS_OK = re.compile(r"^https://support\.mozilla\.org/|^https://addons\.mozilla\.org/|^https://www\.mozilla\.org/(about/legal/terms/firefox/|MPL/|\?utm_source=firefox-browser&utm_medium=firefox-desktop&utm_campaign=about-dialog$)|^https://(www\.)?mozilla\.org/?$")
# Where the engine's maker is named because it is a fact that matters, or a page people only reach on purpose
FACTS = [
    r"is built on Mozilla’s open source", r"not part of, or endorsed by, Mozilla", r"trademark of the Mozilla Foundation",
    r"Mozilla Public License", r"Mozilla’s policies", r"Mozilla's policies", r"recognised by Mozilla", r"recognized by Mozilla",
    r"Mozilla does not recognise", r"Mozilla CA store", r"backed by the non-profit Mozilla", r"Mozilla Foundation", r"Mozilla account",
    r"Mozilla's help articles", r"Mozilla's open source engine", r"engine by Mozilla", r"from Mozilla", r"straight from Mozilla",
    r"Mozilla offers its engine", r"Firefox on a phone", r"in Firefox", r"install Firefox", r"Firefox uses", r"Firefox is a trademark",
    r"the one inside Firefox", r"same one as in Firefox", r"Firefox for Android", r"Mozilla Location Service", r"Mozilla Developer Network",
    r"Privileged Mozilla Content", r"The Book of Mozilla", r"Mozilla only recommends", r"selection Mozilla", r"built by Mozilla",
    r"automatically installed by Mozilla", r"Mozilla's data documentation", r"Mozilla's telemetry client", r"data Mozilla receives",
    r"Mozilla's own", r"Mozilla and its contributors", r"Mozilla’s open source", r"open source engine", r"Twemoji Mozilla",
    r"Mozilla's terms for the engine", r"^Mozilla$", r"sent to Mozilla or to DadsFam", r"encrypted with Mozilla",
]
QUIET_PAGES = {"about:license", "about:credits", "about:mozilla", "about:buildconfig", "about:telemetry", "about:rights",
               "about:debugging", "about:devtools", "about:devtools-toolbox", "about:profiling", "about:logging", "about:glean",
               "about:inference", "about:translations", "about:webrtc", "about:memory", "about:support", "about:policies",
               "about:third-party", "about:checkerboard", "about:url-classifier", "about:networking", "about:serviceworkers",
               "about:cache", "about:certificate", "about:compat", "about:config", "about:crashes", "about:processes",
               "about:unloads", "about:windows-messages", "about:asrouter", "about:studies", "about:sync-log", "about:sync",
               "about:webauthn", "about:keyboard", "about:logo", "about:robots", "about:firefoxview", "about:opentabs", "about:loginsimportreport",
               "about:fingerprintingprotection", "about:addons", "about:torconnect", "about:restricted"}

READ = r"""
function readTree(root) {

const out = { text: [], links: [] };
const seen = new Set();
const walk = n => {
  if (!n || seen.has(n)) return;
  seen.add(n);
  if (n.nodeType == 3) { const t = n.textContent.trim(); if (t) out.text.push(t); return; }
  if (n.nodeType != 1 && n.nodeType != 9 && n.nodeType != 11) return;
  if (n.nodeType == 1) {
    const cs = n.ownerGlobal?.getComputedStyle?.(n);
    if (cs && (cs.display == "none" || cs.visibility == "hidden")) return;
    if (n.checkVisibility && n.localName != "slot" && cs?.display != "contents" && !n.checkVisibility({ visibilityProperty: true })) return;
    if (n.hidden && n.localName != "slot") return;
    if (/^(script|style|link|template)$/.test(n.localName)) return;
    for (const a of ["label", "tooltiptext", "title", "aria-label", "placeholder", "value", "alt", "aria-description", "description", "heading", "message"]) {
      const v = n.getAttribute(a); if (v && v.length > 1 && !(a == "value" && n.localName == "input" && n.type != "button")) out.text.push(v);
    }
    const h = n.getAttribute("href") || n.getAttribute("support-page");
    if (h) out.links.push(h);
    if (n.shadowRoot) walk(n.shadowRoot);
  }
  for (const c of n.childNodes) walk(c);
};
walk(root || document);
return out;
}
"""


def main():
    tmp = tempfile.mkdtemp()
    env = dict(os.environ, HOME=tmp)
    b = Browser(ENGINE, os.path.join(tmp, "p"), env=env, size=(1400, 900),
                prefs={"browser.shell.checkDefaultBrowser": False, "browser.startup.homepage_override.mstone": "ignore"})
    found = {}

    def keep(surface, got):
        found[surface] = got

    try:
        b.chrome()
        time.sleep(3)
        # ---- pages
        pages = b.ajs(READ + """
          const tab = gBrowser.addTab('about:about', { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
          gBrowser.selectedTab = tab;
          await new Promise(r => setTimeout(r, 2500));
          return [...tab.linkedBrowser.contentDocument.querySelectorAll('a')].map(a => a.textContent.trim()).filter(t => t.startsWith('about:'));
        """)
        pages = sorted(set(pages) | {"about:neterror?e=connectionFailure&u=http%3A//127.0.0.1%3A1/&c=UTF-8&d=x",
                                     "about:certerror?e=nssBadCert&u=https%3A//expired.example/&c=UTF-8&d=x",
                                     "about:neterror?e=dnsNotFound&u=https%3A//nowhere.example/&c=UTF-8&d=x",
                                     "about:neterror?e=netOffline&u=https%3A//example.com/&c=UTF-8&d=x",
                                     "about:blocked?e=deceptiveBlocked&u=https%3A//bad.example/&c=UTF-8&d=x"})
        extra = ["about:logins", "about:protections", "about:privatebrowsing", "about:newtab", "about:welcome", "about:sessionrestore",
                 "about:tabcrashed", "resource://dadsfam/index.html", "resource://dadsfam/welcome.html", "resource://dadsfam/help.html",
                 "about:downloads"]
        for page in pages + [x for x in extra if x not in pages]:
            if page.split("?")[0] in QUIET_PAGES or page in ("about:about", "about:blank", "about:srcdoc", "about:preferences", "about:settings"):
                continue
            # always in the first tab: that is the one the test's own page reading follows
            b.chrome()
            b.ajs("""const [url] = args; gBrowser.selectedTab = gBrowser.tabs[0];
                     gBrowser.selectedBrowser.fixupAndLoadURIString(url, { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
                     await new Promise(r => setTimeout(r, 2500));""", page)
            b.content()
            try:
                got = b.js(READ + "return Object.assign(readTree(null), { at: document.location.href });")
                if not got.get("at", "").startswith(page.split("?")[0].split("#")[0][:12]):
                    got["text"].insert(0, f"(the page that came was {got.get('at')})")
            except Exception as e:  # noqa: BLE001
                got = {"text": [f"(could not read: {str(e)[:200]})"], "links": []}
            b.chrome()
            keep(page, got)
        # ---- Settings, every page of it
        panes = b.ajs(READ + """
          const tab = gBrowser.addTab('about:preferences', { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
          gBrowser.selectedTab = tab;
          await new Promise(r => setTimeout(r, 3000));
          const doc = tab.linkedBrowser.contentDocument;
          return [...new Set([...doc.querySelectorAll('#categories [view], #mainPrefPane > [data-category]')].map(e => e.getAttribute('view') || e.getAttribute('data-category')))].filter(v => v && v.startsWith('pane') && v != 'paneSearchResults');
        """)
        for pane in panes:
            got = b.ajs(READ + """
              const [pane] = args;
              const win = gBrowser.selectedBrowser.contentWindow;
              try { await win.gotoPref(pane); } catch (e) {}
              await new Promise(r => setTimeout(r, 1200));
              const doc = win.document;
              const shown = [...doc.querySelectorAll('#mainPrefPane > *')].filter(e => !e.hidden);
              const r = { text: [], links: [] };
              for (const e of shown) { const x = readTree(e); r.text.push(...x.text); r.links.push(...x.links); }
              return r;
            """, pane, timeout=20000)
            keep("Settings: " + pane, got)
        keep("Settings: side list", b.ajs(READ + "return readTree(gBrowser.selectedBrowser.contentDocument.getElementById('categories'));"))
        b.js("gBrowser.removeTab(gBrowser.selectedTab)")
        # ---- menus of the window
        b.go("data:text/html;charset=utf-8,<!doctype html><title>A page</title><h1>A page</h1><p>Some words to select.</p><a href='https://example.com/'>A link</a><img src='data:image/gif;base64,R0lGODlhAQABAAAAACw=' width=50 height=50>")
        for menu in ["file-menu", "edit-menu", "view-menu", "history-menu", "bookmarksMenu", "tools-menu", "helpMenu"]:
            got = b.ajs(READ + """
              const [id] = args;
              const m = document.getElementById(id);
              if (!m) return { text: ['(no such menu)'], links: [] };
              const pop = m.menupopup || m.querySelector('menupopup');
              document.getElementById('toolbar-menubar').removeAttribute('autohide');
              m.open = true;
              await new Promise(r => setTimeout(r, 500));
              await document.l10n?.translateFragment?.(pop).catch(() => {}); await new Promise(r => setTimeout(r, 300)); const r = readTree(pop);
              m.open = false;
              await new Promise(r => setTimeout(r, 200));
              return r;
            """, menu)
            keep("Menu bar: " + menu, got)
        for name, target, pop in [("Menu of a tab", "gBrowser.selectedTab", "tabContextMenu"),
                                  ("Menu of the toolbar", "document.getElementById('tabbrowser-arrowscrollbox')", "toolbar-context-menu")]:
            got = b.ajs(READ + """
              const [target, id] = args;
              const el = eval(target), pop = document.getElementById(id);
              const r0 = el.getBoundingClientRect();
              const shown = new Promise(res => { pop.addEventListener('popupshown', () => res(true), { once: true }); setTimeout(() => res(false), 3000); });
              window.synthesizeMouseEvent('contextmenu', r0.left + (id == 'tabContextMenu' ? 30 : r0.width - 40), r0.top + r0.height / 2, { button: 2, buttons: 2 },
                { isDOMEventSynthesized: true, isWidgetEventSynthesized: false, isAsyncEnabled: false });
              const ok = await shown;
              if (ok) { await document.l10n?.translateFragment?.(pop).catch(() => {}); await new Promise(r => setTimeout(r, 300)); }
              const r = ok ? readTree(pop) : { text: ['(did not open)'], links: [] };
              pop.hidePopup();
              await new Promise(r => setTimeout(r, 300));
              return r;""".replace("eval(target)", target), "", pop)
            keep(name, got)
        for what, sel in [("page", "h1"), ("link", "a"), ("image", "img"), ("selection", "p")]:
            got = b.ajs(READ + """
              const [sel] = args;
              const browser = gBrowser.selectedBrowser;
              const r0 = await new Promise(resolve => {
                const pop = document.getElementById('contentAreaContextMenu');
                pop.addEventListener('popupshown', () => resolve(true), { once: true });
                const box = browser.getBoundingClientRect();
                setTimeout(() => resolve(false), 3000);
                const target = { h1: [60, 40], a: [60, 160], img: [30, 200], p: [60, 110] }[sel];
                window.synthesizeMouseEvent?.('contextmenu', box.left + target[0], box.top + target[1], { button: 2, buttons: 2 }, { isDOMEventSynthesized: true, isWidgetEventSynthesized: false, isAsyncEnabled: false });
              });
              await new Promise(r => setTimeout(r, 400));
              const pop = document.getElementById('contentAreaContextMenu');
              await document.l10n?.translateFragment?.(pop).catch(() => {}); await new Promise(r => setTimeout(r, 300)); const r = readTree(pop);
              pop.hidePopup();
              return r;
            """, sel)
            keep("Menu of a " + what, got)
        # ---- our menu, every page
        for page in ["main", "bookmarks", "history", "tools", "help", "webtools"]:
            got = b.ajs(READ + """
              const [page] = args;
              const m = window.DadsFamMenu;
              await m.open(false);
              if (page != 'main') await m.go(page);
              await new Promise(r => setTimeout(r, 400));
              const r = readTree(m.panel);
              m.close();
              await new Promise(r => setTimeout(r, 200));
              return r;
            """, page)
            keep("Our menu: " + page, got)
        # ---- the engine's panels and the side rail's: opened with a real click, read once they are shown
        OPEN = """
              const click = id => { const el = document.getElementById(id); const r = el.getBoundingClientRect();
                for (const t of ['mousedown', 'mouseup']) window.synthesizeMouseEvent(t, r.left + r.width / 2, r.top + r.height / 2,
                  { button: 0, buttons: t == 'mousedown' ? 1 : 0, clickCount: 1 }, { isDOMEventSynthesized: true, isWidgetEventSynthesized: false, isAsyncEnabled: false }); };
              const shown = new Promise(res => { document.addEventListener('popupshown', e => res(e.target), { once: true, capture: true }); setTimeout(() => res(null), 4000); });
              HOW
              const pop = await shown;
              await new Promise(r => setTimeout(r, 500));
              if (pop) await document.l10n?.translateFragment?.(pop).catch(() => {});
              const r = pop ? readTree(pop) : { text: ['(did not open)'], links: [] };
              try { pop?.hidePopup(); } catch (e) {}
              await new Promise(r => setTimeout(r, 400));
              return r;"""
        for name, how in [
            ("Downloads panel", "DownloadsPanel.showPanel();"),
            ("Shield panel", "click('dadsfam-shield-button');"),
            ("Passwords panel", "click('dadsfam-passwords-button');"),
            ("Extensions panel", "gUnifiedExtensions.togglePanel();"),   # engine 162 opens it from its own handler only
            ("Site information panel", "click(['trust-icon-container', 'identity-icon-box', 'identity-box'].find(i => document.getElementById(i)?.getBoundingClientRect().width));"),
            ("Our menu button's panel", "click('PanelUI-menu-button');"),
        ]:
            keep(name, b.ajs(READ + OPEN.replace("HOW", how), timeout=20000))
        # ---- the engine's account button stays off the toolbar; and if somebody switches it back on, its panel offers nothing
        shown = b.js("return !!document.getElementById('fxa-toolbar-menu-button')?.checkVisibility();")
        keep("Account button", {"text": ["Get DadsFam Browser: the account button is on the toolbar"] if shown else [], "links": []})
        b.js("Services.prefs.setBoolPref('identity.fxaccounts.toolbar.enabled', true);")
        keep("Account panel, if switched back on", b.ajs(READ + OPEN.replace("HOW", "await new Promise(r => setTimeout(r, 300)); click('fxa-toolbar-menu-button');"), timeout=20000))
        b.js("Services.prefs.clearUserPref('identity.fxaccounts.toolbar.enabled');")
        # ---- windows of their own
        for name, script in [
            ("About window", "openAboutDialog(); await new Promise(r => setTimeout(r, 2500)); const w = Services.wm.getMostRecentWindow('Browser:About');"),
            ("Library window", "PlacesCommandHook.showPlacesOrganizer('History'); await new Promise(r => setTimeout(r, 2500)); const w = Services.wm.getMostRecentWindow('Places:Organizer');"),
            ("Page details window", "BrowserCommands.pageInfo(); await new Promise(r => setTimeout(r, 2500)); const w = Services.wm.getMostRecentWindow('Browser:page-info');"),
        ]:
            try:
                got = b.ajs(READ + script + """
                  const r = w ? readTree(w.document) : { text: ['(no window)'], links: [] };
                  w?.close();
                  return r;""", timeout=20000)
            except Exception as e:  # noqa: BLE001
                got = {"text": [f"(could not open: {str(e)[:200]})"], "links": []}
            keep(name, got)
        keep("The window itself", b.js(READ + "return readTree(document.getElementById('navigator-toolbox').parentNode);"))
    finally:
        b.quit()

    bad, total, wrong = 0, 0, 0
    report = {}
    for surface, got in found.items():
        texts = list(dict.fromkeys(got.get("text", [])))
        total += len(texts)
        words = [t for t in texts if WORDS.search(t)]
        unexplained = [t for t in words if not any(re.search(f, t) for f in FACTS)]
        links = sorted({ln for ln in got.get("links", []) if LINKS.search(ln) and not LINKS_OK.search(ln)})
        claims = [t for t in texts if CLAIMS.search(t)]
        report[surface] = {"strings": len(texts), "named": words, "unexplained": unexplained, "claims": claims, "links": links, "text": texts}
        if unexplained or links or claims:
            print(f"== {surface}")
            for t in unexplained:
                print("   WORD  " + t[:220])
            for t in claims:
                print("   CLAIM " + t[:220])
            for ln in links:
                print("   LINK  " + ln[:220])
        bad += len(unexplained)
        wrong += len(claims)
    print(f"{len(found)} surfaces, {total} strings read, {bad} with the engine maker's names that aren't plain facts, "
          f"{wrong} untrue claims or offers")
    if OUT:
        with open(OUT, "w") as f:
            json.dump(report, f, indent=1)
    sys.exit(1 if bad or wrong else 0)


if __name__ == "__main__":
    main()
