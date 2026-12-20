/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Light, dark or automatic, and how wide the rail is. */

import { eachBrowserWindow, pref } from "resource://dadsfam/ui/util.sys.mjs";

const THEMES = {
  auto: "default-theme@mozilla.org",
  light: "firefox-compact-light@mozilla.org",
  dark: "firefox-compact-dark@mozilla.org",
};
const RAIL = "dadsfam.rail";            // "labels", "icons" or "hidden"

const watcher = { observe() { eachBrowserWindow(win => look.rail(win)); } };
let watching = false;

export const look = {
  window(win) {
    this.rail(win);
    if (!watching) {
      watching = true;
      Services.prefs.addObserver(RAIL, watcher);
    }
  },

  rail(win) {
    const v = pref.str(RAIL, "labels"), doc = win.document;
    doc.documentElement.setAttribute("dadsfam-rail", ["labels", "icons", "hidden"].includes(v) ? v : "labels");
    // The logo is the main menu. With the rail hidden it moves to the start of the top row, so the menu is never out of reach.
    const button = doc.getElementById("PanelUI-button"), bar = doc.getElementById("dadsfam-rail"), row = doc.getElementById("nav-bar");
    if (!button || !bar || !row || bar.hidden) return;
    if (v == "hidden" && button.parentNode == bar) row.prepend(button);
    else if (v != "hidden" && button.parentNode != bar) bar.prepend(button);
  },

  get railSize() { return pref.str(RAIL, "labels"); },
  set railSize(v) { Services.prefs.setStringPref(RAIL, v); },

  /** "auto", "light", "dark", or "" when somebody picked a theme from the add-ons site. */
  get mode() {
    const id = pref.str("extensions.activeThemeID", THEMES.auto);
    return Object.keys(THEMES).find(k => THEMES[k] == id) || "";
  },

  async setMode(mode) {
    const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
    const theme = await AddonManager.getAddonByID(THEMES[mode]);
    if (!theme) throw new Error("theme not found: " + mode);
    await theme.enable();
  },
};
