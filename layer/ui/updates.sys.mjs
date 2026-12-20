/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Updates, as people see them. The updater itself works outside the browser (a service on Linux, the launcher on Windows)
 * and puts every engine in a folder of its own, so an open browser is never disturbed. This part notices when a newer one
 * is in place, says so without getting in the way, and can restart into it. */

import { eachBrowserWindow, note } from "resource://dadsfam/ui/util.sys.mjs";
import { ask } from "resource://dadsfam/ui/windows.sys.mjs";

const EVERY = 15 * 60 * 1000;
const WINDOWS = Services.appinfo.OS == "WINNT";
const state = { ready: false, facts: null, timer: null, asked: 0 };

/** Where the updater keeps things: the folder above "engines". null when this engine wasn't put there by the updater. */
function home() {
  const mine = Services.dirsvc.get("GreD", Ci.nsIFile);
  return mine.parent?.leafName == "engines" ? { mine: mine.leafName, base: mine.parent.parent } : null;
}

const inside = (base, name) => { const f = base.clone(); f.append(name); return f; };

async function current(base) {
  if (WINDOWS) return (await IOUtils.readUTF8(inside(base, "current").path)).trim();
  return inside(base, "engine").target.split("/").at(-1);
}

async function look() {
  const h = home();
  if (!h) return;
  try { state.ready = (await current(h.base)) != h.mine; } catch (e) { state.ready = false; }
  try {
    const text = await IOUtils.readUTF8(inside(h.base, "status").path);
    state.facts = Object.fromEntries(text.split("\n").filter(l => l.includes("=")).map(l => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1)]));
  } catch (e) { state.facts = null; }
  eachBrowserWindow(win => win.document.documentElement.toggleAttribute("dadsfam-update", state.ready));
  // Linux has a timer for this. On Windows our launcher looks when the browser is opened, and some people never close it.
  const now = Date.now() / 1000, age = now - Number(state.facts?.when || 0);
  if (WINDOWS && !state.ready && age > 4 * 3600 && now - state.asked > 3600) {
    state.asked = now;
    ask("--look");
  }
}

function when(seconds) {
  const d = new Date(Number(seconds) * 1000), now = new Date();
  if (!Number(seconds) || isNaN(d)) return "";
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  return days == 0 ? `today at ${time}` : days == 1 ? `yesterday at ${time}` : `on ${d.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
}

export const updates = {
  state,
  look,

  ready() {
    look().catch(e => note("updates", e));
    if (state.timer) return;
    state.timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
    state.timer.initWithCallback(() => look().catch(e => note("updates", e)), EVERY, Ci.nsITimer.TYPE_REPEATING_SLACK);
  },

  /** One line for the Shield panel: how fresh this browser is. */
  line() {
    const f = state.facts, engine = Services.appinfo.version;
    if (state.ready) return { state: "warn", text: "A newer version is in place. Restart the browser to use it." };
    if (!f) return { state: "ok", text: `Engine ${engine}. Security updates come by themselves.` };
    if (f.state == "problem") return { state: "warn", text: f.message || "The last update didn't work. It is tried again by itself." };
    if (f.state == "working") return { state: "ok", text: `Getting a newer engine${f.step == "downloading" ? ` (${f.percent}%)` : ""}. You can carry on.` };
    const at = when(f.when);
    return { state: "ok", text: `Engine ${engine} is the newest${at ? `, checked ${at}` : ""}` };
  },

  /** Close, and let the launcher open the newer version once this one is gone. Tabs come back. */
  restart() {
    const cancel = Cc["@mozilla.org/supports-PRBool;1"].createInstance(Ci.nsISupportsPRBool);
    Services.obs.notifyObservers(cancel, "quit-application-requested", "restart");
    if (cancel.data) return false;                                     // a download is running, and they want to wait for it
    const file = Cc["@mozilla.org/file/local;1"].createInstance(Ci.nsIFile);
    file.initWithPath(WINDOWS ? inside(home().base, "DadsFam Browser.exe").path : Services.env.get("MOZ_APP_LAUNCHER") || "/usr/bin/dadsfam-browser");
    if (!file.exists()) return false;
    Services.prefs.setBoolPref("browser.sessionstore.resume_session_once", true);
    const p = Cc["@mozilla.org/process/util;1"].createInstance(Ci.nsIProcess);
    p.init(file);
    p.startHidden = true;
    const args = ["--when-closed", String(Services.appinfo.processID)];
    p.runwAsync(args, args.length);
    Services.startup.quit(Ci.nsIAppStartup.eAttemptQuit);
    return true;
  },
};
