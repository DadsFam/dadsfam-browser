/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Shield: checks by itself that this browser really uses DadsFam Shield DNS and that blocking works, and shows it. */

import { updates } from "resource://dadsfam/ui/updates.sys.mjs";
import { eachBrowserWindow, el, icon, note, openBeside, panel, pref, safe, topWindow } from "resource://dadsfam/ui/util.sys.mjs";

const BUTTON = "dadsfam-shield-button";
const TEST_DOMAIN = "doubleclick.net";            // an advert domain that every Shield list blocks
const EVERY = 10 * 60 * 1000;
const WORDS = {
  on: ["Shield", "You're protected", "Adverts, trackers and scams are being blocked"],
  warn: ["Check", "Partly protected", "Shield answered, but something needs a look"],
  off: ["Off", "Shield isn't connected", "uBlock still blocks adverts inside the browser"],
  checking: ["Shield", "Checking…", "Testing your connection to Shield"],
};

const state = { level: "checking", rows: [], at: 0, busy: null, timer: null };

/** One DNS question, "what is the address of name?", written the way secure DNS wants it in a web address. */
export function question(name) {
  const b = [0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0];
  for (const part of name.split(".")) b.push(part.length, ...[...part].map(c => c.charCodeAt(0)));
  b.push(0, 0, 1, 0, 1);
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** True when the answer means "blocked": no such name, no answer, or the address 0.0.0.0. */
export function isBlocked(buffer) {
  const v = new Uint8Array(buffer);
  if (v.length < 12) throw new Error("the answer is too short");
  const code = v[3] & 15, questions = (v[4] << 8) | v[5], answers = (v[6] << 8) | v[7];
  if (code == 3 || code == 5) return true;
  if (code) throw new Error("the server answered with error " + code);
  if (!answers) return true;
  const skipName = o => {
    while (o < v.length) {
      if (!v[o]) return o + 1;
      if ((v[o] & 0xc0) == 0xc0) return o + 2;
      o += v[o] + 1;
    }
    return o;
  };
  let o = 12;
  for (let i = 0; i < questions; i++) o = skipName(o) + 4;
  for (let i = 0; i < answers && o < v.length; i++) {
    o = skipName(o);
    const type = (v[o] << 8) | v[o + 1], len = (v[o + 8] << 8) | v[o + 9];
    o += 10;
    if ((type == 1 && len == 4) || (type == 28 && len == 16)) return v.subarray(o, o + len).every(x => !x);
    o += len;
  }
  return true;
}

async function askShield(win) {
  const mode = pref.int("network.trr.mode"), uri = pref.str("network.trr.uri");
  let host = "";
  try { host = Services.io.newURI(uri).host; } catch (e) {}
  const ours = /(^|\.)(dadsfam|adsoff)\.co\.za$/.test(host);
  if (!uri || (mode != 2 && mode != 3)) return { host, ours, why: "secure DNS is switched off" };
  const stop = new win.AbortController(), late = win.setTimeout(() => stop.abort(), 6000), t0 = Date.now();
  try {
    const r = await win.fetch(uri + (uri.includes("?") ? "&" : "?") + "dns=" + question(TEST_DOMAIN),
      { headers: { accept: "application/dns-message" }, cache: "no-store", credentials: "omit", signal: stop.signal });
    const ms = Date.now() - t0;
    if (!r.ok) return { host, ours, why: "the server answered with error " + r.status };
    return { host, ours, connected: true, ms, blocking: isBlocked(await r.arrayBuffer()) };
  } catch (e) {
    return { host, ours, why: e.name == "AbortError" ? "no answer within 6 seconds" : "it can't be reached right now" };
  } finally {
    win.clearTimeout(late);
  }
}

/** The lines about this browser itself. They need no network, so they are looked up again whenever somebody opens the panel:
 * at the very first start, uBlock arrives a few seconds after the first check. */
async function inside() {
  let ubo = false;
  try {
    const { AddonManager } = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
    ubo = !!(await AddonManager.getAddonByID("uBlock0@raymondhill.net"))?.isActive;
  } catch (e) { note("uBlock check", e); }
  const strict = pref.str("browser.contentblocking.category") == "strict";
  const https = pref.bool("dom.security.https_only_mode");
  const noAI = pref.str("browser.ai.control.default") == "blocked";
  const on = "ok", look = "warn";
  return [
    { icon: "shield-check", state: ubo ? on : look, title: "uBlock Origin", text: ubo ? "On in every tab" : "Not running yet. It installs itself on the first start." },
    { icon: "eye-off", state: strict ? on : look, title: "Trackers", text: strict ? "Blocked, strict level" : "Standard level. You can choose Strict in Settings." },
    { icon: "lock", state: https ? on : look, title: "Secure connections", text: https ? "Warns you before an unsafe site opens" : "Off" },
    { icon: "robot", state: noAI ? on : look, title: "No AI, no spying", text: noAI ? "AI features and data reports are locked off" : "Check the settings" },
  ];
}

async function check() {
  if (state.busy) return state.busy;
  return (state.busy = (async () => {
    state.level = "checking";
    paint();
    const win = topWindow();
    if (!win) return;
    const dns = await askShield(win);
    const on = "ok", look = "warn", bad = "bad";
    state.rows = [
      { icon: "server", state: dns.connected ? (dns.ours ? on : look) : bad, title: dns.ours || !dns.host ? "Shield DNS" : "Secure DNS",
        text: !dns.connected ? `Not connected: ${dns.why}. Your normal DNS is used for now.`
          : dns.ours ? `Connected, answered in ${dns.ms} ms` : `Connected to ${dns.host}, which isn't Shield` },
      { icon: "block", state: dns.connected && dns.blocking ? on : dns.connected ? bad : look, title: "Adverts and scams",
        text: !dns.connected ? "Waiting for Shield" : dns.blocking ? "Working: the test advert was blocked" : "Shield answered, but let the test advert through" },
      ...await inside(),
    ];
    state.level = !dns.connected ? "off" : dns.ours && dns.blocking ? "on" : "warn";
    state.at = Date.now();
    paint();
  })().catch(e => note("Shield check", e)).finally(() => { state.busy = null; }));
}

function paint() {
  const [label, title] = WORDS[state.level];
  eachBrowserWindow(win => {
    const b = win.document.getElementById(BUTTON);
    if (b) {
      b.setAttribute("df-state", state.level);
      b.setAttribute("label", label);
      b.setAttribute("tooltiptext", title + ". Click for details.");
    }
    const p = win.document.getElementById("dadsfam-shield-panel");
    if (p) fill(win, p);
  });
  for (const fn of watchers) safe("Shield watcher", fn);
}

/** The last row isn't about Shield, but about the same question: am I safe? An old engine isn't. */
function fresh() {
  if (!state.rows.length) return [];
  return [{ icon: "sync", title: "Updates", ...updates.line() }];
}

const watchers = new Set();

function fill(win, p) {
  const doc = win.document, body = p.querySelector(".df-panel-body");
  const [, title, text] = WORDS[state.level];
  const go = fn => () => { p.hidePopup(); fn(); };
  const again = el(doc, "button.df-button.df-primary", { type: "button", onclick: () => check(), disabled: state.level == "checking" }, "Check again");
  body.replaceChildren(
    el(doc, "div.df-hero", { "data-state": state.level },
      el(doc, "span.df-hero-badge", null, icon(doc, { on: "shield-check", warn: "shield-alert", off: "shield-off", checking: "shield" }[state.level])),
      el(doc, "div", null, el(doc, "div.df-hero-title", { role: "status" }, title), el(doc, "div.df-hero-text", null, text))),
    el(doc, "div.df-rows", null, [...state.rows, ...fresh()].map(r =>
      el(doc, "div.df-row", { "data-state": r.state }, icon(doc, r.icon),
        el(doc, "div.df-row-words", null, el(doc, "div.df-row-title", null, r.title), el(doc, "div.df-row-text", null, r.text)),
        el(doc, "span.df-mark", { role: "img", "aria-label": { ok: "Good", warn: "Needs a look", bad: "Not working" }[r.state] },
          icon(doc, { ok: "check", warn: "minus", bad: "close" }[r.state]))))),
    el(doc, "div.df-foot", null, again,
      el(doc, "button.df-button", { type: "button", onclick: go(() => win.openPreferences("privacy-doh")) }, "DNS settings"),
      el(doc, "button.df-button", { type: "button", onclick: go(() => win.openTrustedLinkIn("https://adsoff.co.za/", "tab")) }, "AdsOff")),
    el(doc, "div.df-small", null, state.at ? "Checked at " + new Date(state.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : " "));
}

export const shield = {
  state,
  check,
  watch(fn) { watchers.add(fn); },
  words: () => WORDS[state.level],

  ready() {
    paint();
    if (state.timer) return;
    state.timer = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
    state.timer.initWithCallback(() => check(), EVERY, Ci.nsITimer.TYPE_REPEATING_SLACK);
    let soon = null;
    Services.obs.addObserver(() => {                       // a new Wi-Fi, a VPN switched on: look again once it settles
      const win = topWindow();
      if (!win) return;
      win.clearTimeout(soon);
      soon = win.setTimeout(() => check(), 3000);
    }, "network:link-status-changed");
    check();
  },

  open(win, anchor) {
    const p = panel(win, "dadsfam-shield-panel", "Shield");
    if (p.state == "open") return p.hidePopup();
    Promise.all([inside(), updates.look()]).then(([own]) => {
      if (state.rows.length) state.rows = [...state.rows.slice(0, -own.length), ...own];
      fill(win, p);
    }).catch(e => note("Shield panel", e));
    fill(win, p);
    openBeside(win, p, anchor || win.document.getElementById(BUTTON));
    if (Date.now() - state.at > 15000) check();
  },
};
