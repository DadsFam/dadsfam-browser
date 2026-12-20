/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Our start page, welcome page and private page, in place of the engine's. */

import { BASE, pref, safe, START, WELCOME } from "resource://dadsfam/ui/util.sys.mjs";

const PRIVATE = START + "?private";
const SHIELD = BASE + "shield.html";
/** The engine's own pages that ours stand in for. The engine's privacy report is the Shield report here, with real numbers. */
const INSTEAD = { "about:home": START, "about:newtab": START, "about:welcome": WELCOME, "about:privatebrowsing": PRIVATE, "about:protections": SHIELD };

/* Version 1 was always dark, and kept that in the engine's folder, not in people's own settings. Somebody who is used to
 * it shouldn't find a white window after the update. New people get light or dark by their computer's own choice. */
function keepDark() {
  const P = Services.prefs, THEME = "extensions.activeThemeID";
  if (pref.bool("dadsfam.toolbar.placed") && !P.prefHasUserValue(THEME) && pref.int("dadsfam.layout") < 2) {
    P.setStringPref(THEME, "firefox-compact-dark@mozilla.org");
  }
}

/* Version 1 called its start page by its address. The engine's own name for it lets Settings say "DadsFam Home". */
function homeByName() {
  const HOME = "browser.startup.homepage";
  if (Services.prefs.prefHasUserValue(HOME) && [START, "resource://dadsfam/"].includes(pref.str(HOME))) Services.prefs.clearUserPref(HOME);
}

const ours = at => (Object.hasOwn(INSTEAD, at) ? INSTEAD[at] : at);

/* When a window opens, the engine compares what it was asked to open with its own answer to "what is the home page?". Only if
 * the two are the same does it put last time's tabs back instead. So the answer itself has to be ours: changing the question
 * on its way to the window would cost people their tabs. */
function homeIsOurs() {
  const { HomePage } = ChromeUtils.importESModule("resource:///modules/HomePage.sys.mjs");
  const get = HomePage.get;
  HomePage.get = function (...args) { return ours(get.apply(this, args)); };
  Object.defineProperty(HomePage, "isDefault", { configurable: true, get: () => get.call(HomePage) === "about:home" });
}

export const pages = {
  settingsAreHere() {
    safe("dark as before", keepDark);
    safe("home page", homeByName);
  },

  start() {
    safe("start page", homeIsOurs);
    safe("new tab page", () => {
      for (const from of ["resource:///modules/AboutNewTab.sys.mjs", "moz-src:///browser/components/newtab/AboutNewTab.sys.mjs"]) {
        let mod = null;
        try { mod = ChromeUtils.importESModule(from); } catch (e) { continue; }
        // Settings > Home and startup > New tabs: our page, or a blank one. An extension that brings a page of its own goes first.
        const ENABLED = "browser.newtabpage.enabled", page = mod.AboutNewTab;
        const choose = () => { if (!page.newTabURL.startsWith("moz-extension:")) page.newTabURL = pref.bool(ENABLED, true) ? START : "about:blank"; };
        choose();
        Services.prefs.addObserver(ENABLED, choose);
        return;
      }
      throw new Error("the engine keeps its new tab page somewhere else now");
    });
    safe("page helper", () => ChromeUtils.registerWindowActor("DadsFam", {
      parent: { esModuleURI: BASE + "ui/actors/DadsFamParent.sys.mjs" },
      child: {
        esModuleURI: BASE + "ui/actors/DadsFamChild.sys.mjs",
        events: { DOMDocElementInserted: { wantUntrusted: true }, "DadsFam:Ask": { capture: true, wantUntrusted: true } },
      },
      matches: [START + "*", WELCOME + "*", SHIELD + "*"],
      messageManagerGroups: ["browsers"],
      // Our pages run in an ordinary, locked-down page process. DadsFamParent checks who is asking, and what for.
      safeForUntrustedWebProcess: true,
    }));
  },

  /** While the window is being put together: what it opens with, and which pages have no address to show. */
  window(win) {
    const first = win.arguments?.[0], swap = at => (at == "about:home" ? at : ours(at));       // for "home" see homeIsOurs()
    if (first instanceof Ci.nsISupportsString) first.data = swap(first.data);
    else if (typeof first == "string") win.arguments[0] = swap(first);
    safe("pages without an address", () => {
      for (const url of [START, WELCOME, SHIELD]) {
        if (!win.gInitialPages.includes(url)) win.gInitialPages.push(url);
        win.gPageIcons[url] = url == SHIELD ? BASE + "icons/shield-check.svg" : "chrome://branding/content/icon32.png";
      }
    });
  },

  ready(win) {
    win.gBrowser.addTabsProgressListener({
      onLocationChange(browser, progress, request, uri) {
        if (progress.isTopLevel && Object.hasOwn(INSTEAD, uri.spec)) {
          safe("our page instead", () => browser.loadURI(Services.io.newURI(INSTEAD[uri.spec]), {
            triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal(),
            loadFlags: Ci.nsIWebNavigation.LOAD_FLAGS_REPLACE_HISTORY,
          }));
        }
      },
    });
    const browser = win.gBrowser.selectedBrowser, at = browser.currentURI?.spec || "";
    if (Object.hasOwn(INSTEAD, at)) browser.loadURI(Services.io.newURI(INSTEAD[at]), { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
    // The engine puts the cursor in the address bar for its own private page. Ours deserves the same.
    const first = win.arguments?.[0], asked = first instanceof Ci.nsISupportsString ? first.data : first;
    if (asked == PRIVATE && win.gURLBar && !win.gURLBar.value) win.gURLBar.select();
  },
};
