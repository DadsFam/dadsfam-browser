/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* What our start page may ask the browser. The page itself is an ordinary page without any rights, so everything it
 * sends is checked here, and the list below is all there is. */

import { blocked } from "resource://dadsfam/ui/blocked.sys.mjs";
import { BASE, note, safe, START, WELCOME } from "resource://dadsfam/ui/util.sys.mjs";
import { tiles } from "resource://dadsfam/ui/tiles.sys.mjs";

const SHIELD = BASE + "shield.html";
const PAGES = [START, WELCOME, SHIELD];
const ORIGIN = START.slice(0, START.indexOf("/", START.indexOf("//") + 2));      // resource://dadsfam

function webAddress(text) {
  const uri = Services.io.newURI(text);
  if (!uri.schemeIs("https") && !uri.schemeIs("http")) throw new Error("not a web address");
  return uri;
}

/** Windows only lets people choose in its own Settings. On Linux it can be done right here. */
async function mainBrowser(win) {
  const { ShellService } = ChromeUtils.importESModule("moz-src:///browser/components/shell/ShellService.sys.mjs");
  if (Services.appinfo.OS == "WINNT") {
    await ShellService.setAsDefault();                                 // ours, see windows.sys.mjs
    return ShellService.isDefaultBrowser(false) ? "done" : "";
  }
  if (!Services.env.get("MOZ_APP_LAUNCHER")) { win.openPreferences("general"); return ""; }
  await ShellService.setAsDefault();
  return ShellService.isDefaultBrowser(false) ? "done" : win.openPreferences("general");
}

const ACTS = {
  /** Everything the page shows. Nothing private is in here: no history, no names. Of Shield's numbers only today's total. */
  async state({ win }) {
    const shield = win.DadsFam?.parts.shield;
    const today = await safe("Shield today", async () => blocked.total((await blocked.numbers()).today), null);
    return {
      tiles: await tiles.list(),
      shield: { level: shield?.state.level || "checking", words: shield?.words() || [], rows: (shield?.state.rows || []).map(r => ({ state: r.state, title: r.title })) },
      blocked: { today },
    };
  },

  /** The Shield report: the numbers of the last 30 days and the addresses stopped most this week. Only for that page. */
  async report({ at }) {
    if (at != SHIELD) throw new Error("no such question");
    const r = await blocked.report(30);
    return { ...r, kinds: blocked.KINDS };
  },

  async "shield-clear"({ at }) {
    if (at != SHIELD) throw new Error("no such question");
    await blocked.clear();
    return true;
  },

  /** What somebody typed in the big box: a web address opens, anything else is looked up with their search engine. */
  search({ win, browser }, text) {
    text = String(text).trim().slice(0, 2000);
    if (!text) return false;
    const F = Ci.nsIURIFixup;
    let flags = F.FIXUP_FLAG_ALLOW_KEYWORD_LOOKUP | F.FIXUP_FLAG_FIX_SCHEME_TYPOS;
    if (win.PrivateBrowsingUtils.isWindowPrivate(win)) flags |= F.FIXUP_FLAG_PRIVATE_CONTEXT;
    const found = Services.uriFixup.getFixupURIInfo(text, flags), uri = webAddress(found.preferredURI.spec);
    browser.loadURI(uri, {
      triggeringPrincipal: Services.scriptSecurityManager.createNullPrincipal({}),
      postData: found.postData,
      loadFlags: Ci.nsIWebNavigation.LOAD_FLAGS_NONE,
    });
    return true;
  },

  async open({ win }, what) {
    const parts = win.DadsFam?.parts || {};
    const doors = {
      settings: () => win.openPreferences(),
      look: () => win.openPreferences("appearance"),
      shield: () => parts.shield.open(win),
      report: () => win.openTrustedLinkIn(SHIELD, "tab"),
      passwords: () => parts.passwords.openManager(win),
      import: () => parts.passwords.importLogins(win),
      addons: () => win.BrowserAddonUI.openAddonsMgr("addons://list/extension"),
      customise: () => win.gCustomizeMode.enter(),
      sync: () => win.gSync.openFxAEmailFirstPage("dadsfam"),
      default: () => mainBrowser(win),
    };
    if (!Object.hasOwn(doors, what)) throw new Error("no such door");
    return (await safe(`open ${what}`, doors[what])) === "done" ? "done" : true;
  },

  tiles: (_, list) => tiles.save(list),
  "tiles-reset": () => tiles.reset(),

  /** Light, dark or automatic, for the welcome page. */
  async look({ win }, mode) {
    const { look } = ChromeUtils.importESModule("resource://dadsfam/ui/look.sys.mjs");
    if (mode == null) return look.mode || "auto";
    if (!["auto", "light", "dark"].includes(mode)) throw new Error("no such look");
    await look.setMode(mode);
    return mode;
  },
};

const open = new Set();

export class DadsFamParent extends JSWindowActorParent {
  async receiveMessage(message) {
    const at = this.manager?.documentURI?.spec.split(/[?#]/)[0];
    const browser = this.browsingContext?.top?.embedderElement, win = browser?.ownerDocument?.defaultView;
    const ours = PAGES.includes(at) && this.manager.documentPrincipal?.originNoSuffix == ORIGIN && !this.browsingContext.parent;
    if (message.name != "Ask" || !ours || !win?.gBrowser) throw new Error("not for this page");
    const { what, with: value } = message.data;
    if (!Object.hasOwn(ACTS, what)) throw new Error("no such question");
    try {
      const answer = await ACTS[what]({ win, browser, at }, value);
      if (what == "state" || what == "report") this.keepUpToDate(win);
      return answer;
    } catch (e) {
      if (!/not a web address|no such/.test(String(e))) note(`start page: ${what}`, e);
      throw e;
    }
  }

  /** Tell the page when Shield changes its mind or stops something, for as long as the page is open. New numbers are passed
   * on at most every two seconds: the page asks for them again, and that is all it needs to know. */
  keepUpToDate(win) {
    if (open.has(this)) return;
    open.add(this);
    if (open.watching) return;
    open.watching = true;
    const tell = () => { for (const actor of open) safe("start page", () => actor.sendAsyncMessage("Changed", {})); };
    win.DadsFam?.parts.shield?.watch(tell);
    let later = null;
    blocked.watch(() => {
      if (later || !open.size) return;
      later = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
      later.initWithCallback(() => { later = null; tell(); }, 2000, Ci.nsITimer.TYPE_ONE_SHOT);
    });
  }

  didDestroy() { open.delete(this); }
}
