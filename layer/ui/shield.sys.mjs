/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Shield: what was stopped, live, and whether the protection itself is working.
 *
 * The numbers come from blocked.sys.mjs, which counts what uBlock Origin, AdsOff Shield and the engine's own lists really
 * stopped. This file shows them: the panel (from the badge at the start of the address, or Shield on the rail), and the
 * check that this browser really uses AdsOff Shield DNS. */

import { blocked, KINDS } from "resource://dadsfam/ui/blocked.sys.mjs";
import { updates } from "resource://dadsfam/ui/updates.sys.mjs";
import { BASE, eachBrowserWindow, el, icon, note, openBeside, panel, pref, safe, topWindow } from "resource://dadsfam/ui/util.sys.mjs";

const BUTTON = "dadsfam-shield-button";
const PANEL = "dadsfam-shield-panel";
export const REPORT = BASE + "shield.html";
const TEST_DOMAIN = "doubleclick.net";            // an advert domain that every Shield list blocks
const EVERY = 10 * 60 * 1000;
const WORDS = {
  on: ["Shield", "You're protected", "Adverts, trackers and scams are being blocked"],
  warn: ["Check", "Partly protected", "Shield answered, but something needs a look"],
  off: ["Off", "Shield DNS isn't connected", "uBlock Origin and the tracker lists still block inside the browser"],
  checking: ["Shield", "Checking…", "Testing your connection to Shield"],
};

/** Each kind of thing Shield stops: one and many, and its icon. */
export const KIND = {
  advert: ["Advert", "Adverts", "megaphone"],
  tracker: ["Tracker", "Trackers", "eye"],
  social: ["Social tracker", "Social trackers", "thumb-up"],
  fingerprinter: ["Fingerprinter", "Fingerprinters", "fingerprint"],
  cryptominer: ["Cryptominer", "Cryptominers", "pickaxe"],
  scam: ["Scam or danger site", "Scam sites", "hook"],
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
      { icon: "server", state: dns.connected ? (dns.ours ? on : look) : bad, title: dns.ours || !dns.host ? "AdsOff Shield DNS" : "Secure DNS",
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
    win.document.getElementById("dadsfam-shield-badge")?.setAttribute("df-dns", state.level == "on" || state.level == "checking" ? "ok" : "warn");
    const p = win.document.getElementById(PANEL);
    if (p?.state == "open") views.get(p)?.health();
  });
  for (const fn of watchers) safe("Shield watcher", fn);
}

const watchers = new Set();

/* ---------------------------------------------------------------- the panel ---------------------------------------------------------------- */

const views = new WeakMap();          // <panel> -> what it shows now

const time = t => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const count = n => n.toLocaleString("en-ZA");

function splitAddress(url) {
  try {
    const u = new URL(url);
    return [u.host.replace(/^www\./, ""), (u.pathname + u.search).replace(/^\/$/, "")];
  } catch (e) {
    return [url, ""];
  }
}

function row(doc, e) {
  const [host, rest] = splitAddress(e.url), [one, , pic] = KIND[e.kind] || KIND.advert;
  return el(doc, "li.df-live-row", { "data-kind": e.kind, title: e.url },
    el(doc, "span.df-kind-tile", null, icon(doc, pic)),
    el(doc, "span.df-live-words", null,
      el(doc, "span.df-live-address", null, el(doc, "b", null, host), el(doc, "span", null, rest)),
      el(doc, "span.df-live-sub", null, `${e.whole ? "Whole page" : one} · ${e.who}`)),
    el(doc, "time.df-live-time", { datetime: new Date(e.t).toISOString() }, time(e.t)));
}

function build(win, p) {
  const doc = win.document, body = p.querySelector(".df-panel-body");
  body.classList.add("df-shield");
  const v = { scope: "page", browser: null, shownTop: null, site: null, busy: false };
  const hero = el(doc, "div.df-shield-hero"), seg = el(doc, "div.df-seg", { role: "tablist", "aria-label": "Show the numbers of" });
  const counts = el(doc, "div.df-counts"), live = el(doc, "div.df-live"), list = el(doc, "ol.df-live-list", { "aria-live": "polite", "aria-relevant": "additions" });
  const siteBox = el(doc, "div.df-site"), health = el(doc, "details.df-health"), foot = el(doc, "div.df-foot");
  for (const [scope, words] of [["page", "This page"], ["today", "Today"], ["week", "This week"]]) {
    seg.append(el(doc, "button.df-seg-button", { type: "button", role: "tab", "data-scope": scope, "aria-selected": String(scope == "page"),
      onclick: () => { v.scope = scope; v.shownTop = null; show(); } }, words));
  }
  live.append(el(doc, "div.df-live-head", null, el(doc, "span.df-live-dot", { "aria-hidden": "true" }), el(doc, "span", null, "Stopped on this page, newest first")), list);
  const go = fn => () => { p.hidePopup(); fn(); };
  foot.append(
    el(doc, "button.df-button.df-primary", { type: "button", onclick: go(() => win.openTrustedLinkIn(REPORT, "tab")) }, icon(doc, "chart"), "Full report"),
    el(doc, "button.df-button", { type: "button", onclick: go(() => win.openPreferences("privacy")) }, "Settings"));
  body.replaceChildren(hero, seg, counts, live, siteBox, health, foot);

  const tiles = new Map();
  for (const k of KINDS) {
    const n = el(doc, "span.df-count-n", null, "0");
    const t = el(doc, "div.df-count", { "data-kind": k }, el(doc, "span.df-kind-tile", null, icon(doc, KIND[k][2])),
      el(doc, "span.df-count-words", null, n, el(doc, "span.df-count-name", null, KIND[k][1])));
    tiles.set(k, { t, n });
    counts.append(t);
  }

  async function numbers() {
    if (v.scope == "page") {
      const page = blocked.page(v.browser);
      return { counts: page?.counts || Object.fromEntries(KINDS.map(k => [k, 0])), total: page?.total || 0, page };
    }
    const all = await blocked.numbers();
    const c = all[v.scope];
    return { counts: c, total: blocked.total(c), page: blocked.page(v.browser) };
  }

  function paintHero(page, total) {
    const web = !!blocked.site(v.browser), off = v.site?.off;
    let tone = "safe", pic = "shield-check", title, text;
    const where = web ? blocked.site(v.browser).replace(/^www\./, "") : "this page";
    if (page?.danger) { tone = "danger"; pic = "shield-alert"; title = "Danger stopped"; text = `A site on a scam or danger list was stopped on ${where}.`; }
    else if (!web) {
      tone = "ours"; pic = "shield"; title = "Nothing to block here";
      const scheme = v.browser?.currentURI?.scheme || "";
      text = /^(about|chrome|resource|moz-extension)$/.test(scheme) ? "This is one of the browser's own pages." : "This page isn't from a web site.";
    }
    else if (off) { tone = "off"; pic = "shield-off"; title = "Shield is off here"; text = `Adverts and trackers on ${where} aren't blocked.`; }
    else if (total) { tone = "blocked"; pic = "shield-solid"; title = `${count(total)} ${total == 1 ? "thing" : "things"} stopped`; text = `On ${where}, since it opened.`; }
    else { title = "Nothing to stop yet"; text = `No adverts or trackers on ${where} so far.`; }
    hero.setAttribute("data-tone", tone);
    hero.replaceChildren(el(doc, "span.df-shield-hero-badge", null, icon(doc, pic)),
      el(doc, "div.df-shield-hero-words", null, el(doc, "div.df-hero-title", { role: "status" }, title), el(doc, "div.df-hero-text", null, text)));
  }

  async function show() {
    v.browser = win.gBrowser.selectedBrowser;
    for (const b of seg.children) b.setAttribute("aria-selected", String(b.dataset.scope == v.scope));
    const { counts: c, total, page } = await numbers();
    const pageNow = blocked.page(v.browser);
    paintHero(pageNow, pageNow?.total || 0);
    for (const k of KINDS) {
      const { t, n } = tiles.get(k), was = n.textContent, now = count(c[k] || 0);
      n.textContent = now;
      t.toggleAttribute("data-some", !!c[k]);
      if (was != now && was != "0" && !win.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        t.classList.remove("df-tick");
        void t.offsetWidth;
        t.classList.add("df-tick");
      }
    }
    counts.setAttribute("aria-label", `${count(total)} stopped`);
    live.hidden = v.scope != "page";
    if (v.scope == "page") paintList(page);
  }

  function paintList(page) {
    const entries = page?.entries || [];
    if (!entries.length) {
      list.replaceChildren(el(doc, "li.df-live-empty", null, blocked.site(v.browser) ? "Nothing stopped on this page yet. New ones show up here as they happen." : "Pages of the browser itself have nothing to stop."));
      v.shownTop = null;
      return;
    }
    const at = v.shownTop ? entries.indexOf(v.shownTop) : -1;
    if (at < 0 || !list.querySelector(".df-live-row")) {
      list.replaceChildren(...entries.slice(0, 100).map(e => row(doc, e)));
    } else if (at > 0) {
      const fresh = entries.slice(0, at).map(e => { const r = row(doc, e); r.classList.add("df-new"); return r; });
      list.prepend(...fresh);
      while (list.children.length > 100) list.lastChild.remove();
      if (list.scrollTop < 40) list.scrollTop = 0;
    }
    v.shownTop = entries[0];
  }

  function paintSite() {
    const site = blocked.site(v.browser);
    siteBox.hidden = !site;
    if (!site) return;
    const s = v.site, on = !s?.off;
    const name = site.replace(/^www\./, "");
    const sw = el(doc, "button.df-switch.df-switch-big", { type: "button", role: "switch", "aria-checked": String(on), "data-on": String(on),
      disabled: v.busy || !s, "aria-label": `Shield on ${name}`, onclick: () => toggle(!on) });
    const text = !s ? "Looking…" : on ? "Adverts, trackers and scams are blocked here."
      : `Off: uBlock Origin and the tracker lists let this site be. AdsOff Shield DNS still blocks known scam and advert addresses everywhere.`;
    siteBox.replaceChildren(el(doc, "div.df-site-words", null, el(doc, "div.df-row-title", null, `Shield on ${name}`), el(doc, "div.df-row-text", null, text)), sw);
    if (s && s.ubo === null && s.off) siteBox.append(el(doc, "div.df-row-text.df-site-note", null, "uBlock Origin didn't answer, so only the tracker lists were changed."));
  }

  async function toggle(on) {
    v.busy = true;
    paintSite();
    try {
      const r = await blocked.setSite(v.browser, !on);
      win.DadsFam?.parts.address?.siteChanged(r.site, !on);
      v.site = await blocked.siteState(v.browser, true);
    } catch (e) {
      note("Shield on this site", e);
    } finally {
      v.busy = false;
      v.shownTop = null;
      paintSite();
      show();
    }
  }

  v.health = () => {
    const rows = [...state.rows, ...(state.rows.length ? [{ icon: "sync", title: "Updates", ...updates.line() }] : [])];
    const [, title, text] = WORDS[state.level];
    const mark = { on: "ok", warn: "warn", off: "bad", checking: "" }[state.level];
    health.replaceChildren(
      el(doc, "summary.df-health-head", { "data-state": mark },
        el(doc, "span.df-mark", null, icon(doc, { ok: "check", warn: "minus", bad: "close", "": "clock" }[mark])),
        el(doc, "span.df-health-words", null, el(doc, "span.df-row-title", null, title), el(doc, "span.df-row-text", null, text)),
        icon(doc, "chevron-down")),
      el(doc, "div.df-rows", null, rows.map(r =>
        el(doc, "div.df-row", { "data-state": r.state }, icon(doc, r.icon),
          el(doc, "div.df-row-words", null, el(doc, "div.df-row-title", null, r.title), el(doc, "div.df-row-text", null, r.text)),
          el(doc, "span.df-mark", { role: "img", "aria-label": { ok: "Good", warn: "Needs a look", bad: "Not working" }[r.state] },
            icon(doc, { ok: "check", warn: "minus", bad: "close" }[r.state]))))),
      el(doc, "div.df-health-foot", null,
        el(doc, "button.df-button", { type: "button", onclick: () => check(), disabled: state.level == "checking" }, "Check again"),
        el(doc, "button.df-button", { type: "button", onclick: go(() => win.openPreferences("privacy-doh")) }, "DNS settings"),
        el(doc, "span.df-small", null, state.at ? "Checked at " + new Date(state.at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "")));
  };

  v.show = show;
  v.refreshSite = async () => {
    v.site = null;
    paintSite();
    const b = win.gBrowser.selectedBrowser;
    const s = await blocked.siteState(b, true).catch(e => { note("Shield site state", e); return null; });
    if (b == win.gBrowser.selectedBrowser) { v.site = s; paintSite(); paintHero(blocked.page(b), blocked.page(b)?.total || 0); }
  };
  // While the panel is open it follows what happens: new blocks, another tab, another page.
  let stop = null;
  const onTab = () => { v.shownTop = null; show(); v.refreshSite(); };
  p.addEventListener("popupshown", () => {
    stop = blocked.watch(changed => { if (!changed.size || changed.has(win.gBrowser.selectedBrowser)) show(); });
    win.gBrowser.tabContainer.addEventListener("TabSelect", onTab);
  });
  p.addEventListener("popuphidden", () => {
    stop?.();
    stop = null;
    win.gBrowser.tabContainer.removeEventListener("TabSelect", onTab);
  });
  views.set(p, v);
  return v;
}

export const shield = {
  state,
  check,
  KIND,
  REPORT,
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
    const p = panel(win, PANEL, "Shield");
    if (p.state == "open") return p.hidePopup();
    const v = views.get(p) || build(win, p);
    v.scope = "page";
    v.shownTop = null;
    v.show();
    v.health();
    v.refreshSite();
    Promise.all([inside(), updates.look()]).then(([own]) => {
      if (state.rows.length) state.rows = [...state.rows.slice(0, -own.length), ...own];
      v.health();
    }).catch(e => note("Shield panel", e));
    const where = anchor || win.document.getElementById("dadsfam-shield-badge") || win.document.getElementById(BUTTON);
    if (where?.id == "dadsfam-shield-badge") p.openPopup(where, "bottomleft topleft", 0, 6, false, false);
    else openBeside(win, p, where);
    if (Date.now() - state.at > 15000) check();
    return undefined;
  },

  /** Used by the tests: what the open panel shows. */
  panelNow(win) {
    const p = win.document.getElementById(PANEL);
    if (!p) return null;
    const q = s => [...p.querySelectorAll(s)];
    return {
      open: p.state == "open",
      title: p.querySelector(".df-hero-title")?.textContent || "",
      counts: Object.fromEntries(q(".df-count").map(t => [t.dataset.kind, Number(t.querySelector(".df-count-n").textContent.replace(/\D/g, "")) || 0])),
      list: q(".df-live-row").map(r => ({ kind: r.dataset.kind, url: r.title, who: r.querySelector(".df-live-sub").textContent.split(" · ")[1] })),
      site: p.querySelector(".df-switch-big")?.getAttribute("aria-checked") || null,
    };
  },
};
