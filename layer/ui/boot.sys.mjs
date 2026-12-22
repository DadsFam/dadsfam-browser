/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Starts the DadsFam window layer on top of the engine.
 *
 * The rule here: nothing of ours may stop the browser from starting. Every step stands on its own, looks for what it
 * needs before using it, and leaves the engine's own window in place when something isn't there. The styles that move or
 * hide parts of the engine's window only work while <html dadsfam="2"> is set, and that is set last. */

import { BASE, pref, problems, safe, topWindow } from "resource://dadsfam/ui/util.sys.mjs";

const parts = {};                 // our modules, loaded when the first window opens

const HOOKS = ["final-ui-startup", "chrome-document-global-created", "browser-delayed-startup-finished"];
const LIST = "browser-window-domcontentloaded-before-tabbrowser";

export const DadsFam = {
  version: "@VERSION@",
  problems,
  parts,
  windowSheet: null,
  /** "" while the layer is on, or why it stays out of the way: "plain" (asked for) or "crashes". */
  off: "",

  /** Called from dadsfam.cfg. The settings people made aren't read yet at that moment, so this only waits for them. */
  start() {
    Services.obs.addObserver(this, "profile-do-change");
    for (const topic of HOOKS) Services.obs.addObserver(this, topic);
    // The engine's own list of things to do while a browser window is put together. Our turn comes when every element
    // is there and before the tabs and the toolbars are set up. If a later engine drops this list, windowReady() below
    // builds the rail a moment later instead.
    safe("window hook", () => Services.catMan.addCategoryEntry(LIST, BASE + "ui/boot.sys.mjs", "DadsFam.browserWindow", false, true));
  },

  /** The profile is open now. This is the first moment a choice somebody made can be seen. */
  settingsAreHere() {
    if (pref.bool("dadsfam.plain")) return this.stop("plain");
    // The engine counts starts that ended in a crash, and goes to Troubleshoot Mode after a few. Before it gets that far,
    // try once without our layer: then people keep their add-ons and know whether it was us.
    if (pref.int("toolkit.startup.recent_crashes") >= 2) return this.stop("crashes");
    this.load("pages")?.settingsAreHere();
    return undefined;
  },

  stop(why) {
    this.off = why;
    for (const topic of HOOKS) safe("stop", () => Services.obs.removeObserver(this, topic));
    safe("stop", () => Services.catMan.deleteCategoryEntry(LIST, BASE + "ui/boot.sys.mjs", false));
  },

  observe(subject, topic) {
    if (topic == "profile-do-change") safe("settings", () => this.settingsAreHere());
    else if (topic == "final-ui-startup") {
      safe("styles", () => this.loadStyles());
      safe("pages", () => this.load("pages")?.start());
      safe("Shield counts", () => this.load("blocked")?.start());       // before the first page asks for anything
    } else if (topic == "chrome-document-global-created") safe("new window", () => this.newDocument(subject));
    else if (topic == "browser-delayed-startup-finished") safe("window ready", () => this.windowReady(subject));
  },

  /** pages.css dresses the built-in pages in every process. window.css is only ever added to the browser's own windows. */
  loadStyles() {
    if (this.windowSheet) return;
    const sss = Cc["@mozilla.org/content/style-sheet-service;1"].getService(Ci.nsIStyleSheetService);
    const uri = name => Services.io.newURI(BASE + "css/" + name);
    safe("page styles", () => sss.loadAndRegisterSheet(uri("pages.css"), sss.USER_SHEET));
    this.windowSheet = sss.preloadSheet(uri("window.css"), sss.USER_SHEET);
  },

  newDocument(win) {
    const href = win?.location?.href || "";
    if (!href.startsWith("chrome://") && !href.startsWith("about:")) return;
    if (href.startsWith("chrome://devtools/")) return;                 // the developer tools have their own themes
    this.loadStyles();
    if (href.startsWith("chrome://")) {
      safe("window styles", () => win.windowUtils.addSheet(this.windowSheet, Ci.nsIDOMWindowUtils.USER_SHEET));
      safe("window icon", () => this.load("windows")?.other(win));
    }
    if (/^about:(preferences|settings)(?![\w-])/.test(href) && !this.off) safe("settings", () => this.load("settings")?.page(win));
  },

  load(name) {
    if (!(name in parts)) {
      parts[name] = safe(`part "${name}"`, () => ChromeUtils.importESModule(`${BASE}ui/${name}.sys.mjs`)[name], null);
    }
    return parts[name];
  },

  browserWindow(win, late = false) {
    safe("window", () => {
      const root = win.document.documentElement;
      if (this.off || root.hasAttribute("dadsfam")) return;
      safe("first page", () => this.load("pages")?.window(win));
      if (this.load("rail")?.build(win, late)) root.setAttribute("dadsfam", "2");
      safe("look", () => this.load("look")?.window(win));
    });
  },

  windowReady(win) {
    this.browserWindow(win, true);
    if (!win.document.documentElement.hasAttribute("dadsfam")) return;
    win.DadsFam = this;
    for (const name of ["rail", "setup", "windows", "pages", "menu", "shield", "address", "passwords", "extras", "updates", "updater"]) {
      const part = this.load(name);
      if (part?.ready) safe(`${name} in this window`, () => part.ready(win));
    }
    win.document.documentElement.setAttribute("dadsfam-ready", "");
    if (Services.env.exists("DADSFAM_SELFTEST") && !this.asked) {
      this.asked = true;
      win.setTimeout(() => this.answer(win, Services.env.get("DADSFAM_SELFTEST")), 1500);
    }
  },

  /** The updater starts every engine once before anybody gets it, without a screen, and names a file for our answer.
   * A page of ours has to come out of a page process too, or the window would be a frame with nothing in it. */
  async answer(win, path) {
    const result = this.selfTest();
    try {
      const page = win.gBrowser.selectedBrowser, title = () => page.contentTitle;
      page.fixupAndLoadURIString(BASE + "index.html", { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
      for (let i = 0; i < 150 && title() != "DadsFam Start"; i++) await new Promise(r => win.setTimeout(r, 200));
      if (title() != "DadsFam Start") { result.ok = false; result.missing.push("our start page: " + title()); }
      win.PanelUI.toggle({ type: "mousedown", button: 0 });
      for (let i = 0; i < 25 && win.DadsFamMenu?.panel.state != "open"; i++) await new Promise(r => win.setTimeout(r, 200));
      if (win.DadsFamMenu?.panel.state != "open") { result.ok = false; result.missing.push("our menu"); }
    } catch (e) {
      result.ok = false;
      result.missing.push(String(e));
    }
    // Small complaints are written down but don't decide anything: with a newer engine, one panel that has to be mended
    // is no reason to take the whole window away from people.
    result.problems = [...problems];
    await IOUtils.writeUTF8(path, JSON.stringify(result));
    Services.startup.quit(Ci.nsIAppStartup.eForceQuit);
  },

  /** Used by the updater's start check: is our window really there? What complained comes along, but only something
   * missing makes it fail: one complaint must not cost the engine its layer, and with it the updater (at "plain"). */
  selfTest() {
    const win = topWindow();
    const root = win?.document?.documentElement;
    const missing = [];
    if (!root?.hasAttribute("dadsfam")) missing.push("our window layer");
    // The rail may be hidden on purpose (Settings, Appearance): then it isn't asked for, and the menu sits in the top row.
    const railHidden = root?.getAttribute("dadsfam-rail") == "hidden";
    for (const id of [...(railHidden ? [] : ["dadsfam-rail"]), "nav-bar", "urlbar", "tabbrowser-tabs", "PanelUI-menu-button"]) {
      const box = win?.document?.getElementById(id)?.getBoundingClientRect();
      if (!box || !box.width || !box.height) missing.push(id);
    }
    return { ok: !missing.length, missing, problems: [...problems] };
  },
};
