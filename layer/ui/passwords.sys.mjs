/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Passwords: what is saved for this site, and whether the helpful parts of the password manager are on. */

import { el, icon, note, openBeside, panel, pref, safe } from "resource://dadsfam/ui/util.sys.mjs";

const BUTTON = "dadsfam-passwords-button";

async function count(origin) {
  try {
    const L = Services.logins;
    return L.countLoginsAsync ? await L.countLoginsAsync(origin, "", "") : L.countLogins(origin, "", "");
  } catch (e) {
    return -1;
  }
}

function hasPrimary() {
  try {
    return Cc["@mozilla.org/security/pk11tokendb;1"].getService(Ci.nsIPK11TokenDB).getInternalKeyToken().hasPassword;
  } catch (e) {
    return false;
  }
}

function openManager(win, filter = "") {
  try {
    const { LoginHelper } = ChromeUtils.importESModule("resource://gre/modules/LoginHelper.sys.mjs");
    LoginHelper.openPasswordManager(win, { filterString: filter, entryPoint: "mainmenu" });
  } catch (e) {
    win.switchToTabHavingURI("about:logins" + (filter ? "?filter=" + encodeURIComponent(filter) : ""), true);
  }
}

function importLogins(win) {
  let MU = safe("import", () => win.MigrationUtils, null);
  for (const path of ["moz-src:///browser/components/migration/MigrationUtils.sys.mjs", "resource:///modules/MigrationUtils.sys.mjs"]) {
    if (MU) break;
    try { MU = ChromeUtils.importESModule(path).MigrationUtils; } catch (e) {}
  }
  try {
    const from = MU.MIGRATION_ENTRYPOINTS || {};
    MU.showMigrationWizard(win, { entrypoint: from.PASSWORDS || from.FILE_MENU });
  } catch (e) {
    const cmd = win.document.getElementById("cmd_file_importFromAnotherBrowser");
    if (cmd) cmd.doCommand();
    else openManager(win);
  }
}

function thisSite(win) {
  try {
    const u = win.gBrowser.currentURI;
    if (u.schemeIs("https") || u.schemeIs("http")) return { origin: u.prePath, host: u.host };
  } catch (e) {}
  return null;
}

async function fill(win, p) {
  const doc = win.document, body = p.querySelector(".df-panel-body");
  const on = pref.bool("signon.rememberSignons", true), site = thisSite(win);
  const [total, here] = await Promise.all([count(""), site ? count(site.origin) : 0]);
  const auto = pref.bool("signon.autofillForms", true), make = pref.bool("signon.generation.enabled", true);
  const leaks = pref.bool("signon.management.page.breach-alerts.enabled", true), primary = hasPrimary();
  const synced = !!pref.str("services.sync.username") && pref.bool("services.sync.engine.passwords", true);
  const rows = [
    site && { icon: "globe", ok: here > 0, title: site.host,
      text: here > 0 ? (here == 1 ? "1 saved login. It fills in by itself." : here + " saved logins. Click the user name box to pick one.")
        : "Nothing saved yet. Sign in once and click Save when asked." },
    { icon: "pencil", ok: on && auto, title: "Fills in by itself", text: !on ? "Off in Settings" : auto ? "On secure sign-in pages" : "Only when you click the box" },
    { icon: "sparkle", ok: make, title: "Strong passwords", text: make ? "Suggested when you sign up somewhere new" : "Off" },
    { icon: "shield-alert", ok: leaks, title: "Leak warnings", text: leaks ? "Open Passwords to see any alerts" : "Off" },
    { icon: "lock", ok: primary, title: "Primary password", text: primary ? "Set. Nobody can open your passwords without it." : "Not set. A good idea if others use this computer." },
    // Only for people who sync: nobody is asked to make an account
    synced && { icon: "sync", ok: true, title: "On your other devices", text: "In sync, encrypted from end to end" },
  ].filter(Boolean);
  const go = fn => () => { p.hidePopup(); fn(); };
  const onlyHere = site && here > 0;
  body.replaceChildren(
    el(doc, "div.df-hero", { "data-state": on ? "on" : "off" },
      el(doc, "span.df-hero-badge", null, icon(doc, "key")),
      el(doc, "div", null, el(doc, "div.df-hero-title", null, on ? "Your passwords" : "Password saving is off"),
        el(doc, "div.df-hero-text", null, total < 0 ? "Saved and encrypted on this computer"
          : total ? `${total} ${total == 1 ? "login" : "logins"} saved, encrypted on this computer` : "Nothing saved yet. What you save is encrypted on this computer."))),
    el(doc, "div.df-rows", null, rows.map(r =>
      el(doc, "div.df-row", { "data-state": r.ok ? "ok" : "idle" }, icon(doc, r.icon),
        el(doc, "div.df-row-words", null, el(doc, "div.df-row-title", null, r.title), el(doc, "div.df-row-text", null, r.text)),
        el(doc, "span.df-mark", { role: "img", "aria-label": r.ok ? "On" : "Not on" }, icon(doc, r.ok ? "check" : "minus"))))),
    el(doc, "div.df-foot", null,
      el(doc, "button.df-button.df-primary", { type: "button", onclick: go(() => openManager(win, onlyHere ? site.host : "")) },
        onlyHere ? "Logins for this site" : "Open Passwords"),
      el(doc, "button.df-button", { type: "button", title: "Bring passwords over from Edge, Chrome or another browser", onclick: go(() => importLogins(win)) }, "Import"),
      onlyHere ? el(doc, "button.df-button", { type: "button", onclick: go(() => openManager(win)) }, "All")
        : el(doc, "button.df-button", { type: "button", onclick: go(() => win.openPreferences("privacy-logins")) }, "Settings")));
}

export const passwords = {
  openManager,
  importLogins,

  async open(win, anchor) {
    const p = panel(win, "dadsfam-passwords-panel", "Passwords");
    if (p.state == "open") return p.hidePopup();
    try { await fill(win, p); } catch (e) { note("Passwords", e); return openManager(win); }
    openBeside(win, p, anchor || win.document.getElementById(BUTTON));
  },
};
