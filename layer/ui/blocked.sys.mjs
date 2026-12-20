/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* What Shield stopped, counted for real.
 *
 * Three things block in this browser: uBlock Origin, AdsOff Shield (the DNS, which answers 0.0.0.0 for a blocked name) and
 * the engine's own tracker and scam lists. All of them end in the same place: a request of a page that is stopped before
 * anything comes back. That end is where this file counts, once per request, whoever stopped it:
 *
 *  - every web request ends with "http-on-stop-request" (or "http-on-failed-opening-request"), with its reason on it.
 *    uBlock (and any other add-on) leaves its name on the request when it cancels it; the engine leaves the kind of list
 *    (tracker, fingerprinter, cryptominer, social, scam); a request to an address that Shield's DNS blocked fails to
 *    connect, and the engine's own DNS cache then still holds Shield's answer, 0.0.0.0. Nothing is guessed: a request that
 *    failed for any other reason isn't counted.
 *  - a tracker script that is swapped for a harmless stand-in (by uBlock, or by the engine's own SmartBlock) never ends,
 *    it is redirected. A redirect watcher counts those.
 *  - the engine sometimes asks twice for the same thing: a quick early look (a "preload") and then the real request. The
 *    two are one thing on the page and are counted once. A request that ends twice is counted once too.
 *
 * Only numbers are written down (by day and kind, and the blocked addresses of the last week), in the profile folder, and
 * nothing of private windows at all. Clearing history clears the addresses. */

import { note, pref, safe } from "resource://dadsfam/ui/util.sys.mjs";

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  AsyncShutdown: "resource://gre/modules/AsyncShutdown.sys.mjs",
  DeferredTask: "resource://gre/modules/DeferredTask.sys.mjs",
});

export const UBO = "uBlock0@raymondhill.net";
export const KINDS = ["advert", "tracker", "social", "fingerprinter", "cryptominer", "scam"];
const FILE = "dadsfam-shield.json";
const DAYS_KEPT = 92, HOST_DAYS_KEPT = 8, HOSTS_PER_DAY = 300, ENTRIES_PER_PAGE = 250, PAGES_PER_TAB = 6;

/* The engine's own lists, by the reason it writes on a request it stopped (nsILoadInfo). */
const REASONS = {
  2001: ["scam", "safe"], 2002: ["scam", "safe"], 2003: ["scam", "safe"], 2006: ["scam", "safe"],
  2004: ["tracker", "engine"], 2007: ["cryptominer", "engine"], 2008: ["fingerprinter", "engine"],
  2009: ["social", "engine"], 2010: ["tracker", "engine"],
};
const BY_ADDON = 6000;
/* Failures after which the DNS answer is worth a look. Anything else that fails is the page's own trouble. */
const DNS_FAILS = new Set([Cr.NS_ERROR_CONNECTION_REFUSED, Cr.NS_ERROR_UNKNOWN_HOST, Cr.NS_ERROR_NET_RESET]);
/* The engine's tracker lists, from the most telling to the least. A blocked address on one of them says what it was. */
const LISTS = [
  ["fingerprint", "fingerprinter"], ["cryptomining", "cryptominer"], ["social", "social"],
  ["analytics-track", "tracker"], ["content-track", "tracker"], ["email-track", "tracker"], ["ads-track", "advert"],
];
const TABLES = "base-fingerprinting-track-digest256,base-cryptomining-track-digest256,social-track-digest256," +
  "social-tracking-protection-facebook-digest256,social-tracking-protection-linkedin-digest256," +
  "social-tracking-protection-twitter-digest256,analytics-track-digest256,content-track-digest256," +
  "base-email-track-digest256,ads-track-digest256,moztest-track-simple";

const PRELOADS = new Set(["TYPE_INTERNAL_SCRIPT_PRELOAD", "TYPE_INTERNAL_MODULE_PRELOAD", "TYPE_INTERNAL_IMAGE_PRELOAD",
  "TYPE_INTERNAL_STYLESHEET_PRELOAD", "TYPE_INTERNAL_FONT_PRELOAD", "TYPE_INTERNAL_JSON_PRELOAD", "TYPE_INTERNAL_TEXT_PRELOAD",
  "TYPE_INTERNAL_FETCH_PRELOAD"].map(k => Ci.nsIContentPolicy[k]).filter(v => v != null));

/** "2026-12-20", on this computer's clock. */
export function dayOf(t = Date.now()) {
  const d = new Date(t);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Monday of the week that t is in, as a day. */
function mondayOf(t = Date.now()) {
  const d = new Date(t);
  d.setHours(12, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return dayOf(d.getTime());
}

const zero = () => Object.fromEntries(KINDS.map(k => [k, 0]));
const total = counts => KINDS.reduce((n, k) => n + (counts?.[k] || 0), 0);

/* ---------------------------------------------------------------- the pages ---------------------------------------------------------------- */

const tabs = new WeakMap();          // <browser> -> { pages: Map(innerWindowId -> page), pending: page | null }

function newPage(key) {
  return { key, entries: [], counts: zero(), total: 0, danger: false, preloads: new Map(), at: Date.now() };
}

function tabOf(browser) {
  let t = tabs.get(browser);
  if (!t) tabs.set(browser, (t = { pages: new Map(), pending: null }));
  return t;
}

/** The record of the page that a browser shows now. A whole page that was blocked a moment ago belongs to the error page
 * (or uBlock's warning page) that came in its place. */
function pageNow(browser, create = false) {
  const key = browser?.innerWindowID;
  if (!key) return null;
  const t = tabs.get(browser);
  let page = t?.pages.get(key);
  if (!page && t?.pending && t.pending.from != key && Date.now() - t.pending.at < 30000) {   // never the page it replaced
    page = t.pending;
    page.key = key;
    t.pending = null;
    t.pages.set(key, page);
  }
  if (!page && create) {
    page = newPage(key);
    tabOf(browser).pages.set(key, page);
  }
  if (page && t?.pages.size > PAGES_PER_TAB) {          // pages gone back to can come back from memory, a few of them
    for (const k of t.pages.keys()) { if (t.pages.size <= PAGES_PER_TAB) break; if (k != key) t.pages.delete(k); }
  }
  return page || null;
}

/* ---------------------------------------------------------------- the store ---------------------------------------------------------------- */

const store = {
  data: { v: 1, days: {}, hosts: {} },
  ready: null,
  task: null,
  early: [],

  path() { return PathUtils.join(PathUtils.profileDir, FILE); },

  load() {
    if (this.ready) return this.ready;
    this.ready = (async () => {
      try {
        const d = await IOUtils.readJSON(this.path());
        if (d && d.v == 1 && typeof d.days == "object" && typeof d.hosts == "object") this.data = { v: 1, days: d.days || {}, hosts: d.hosts || {} };
      } catch (e) {
        if (!DOMException.isInstance(e) || e.name != "NotFoundError") note("Shield numbers", e);
      }
      this.prune();
      for (const e of this.early.splice(0)) this.add(e);
      this.task = new lazy.DeferredTask(() => this.write(), 15000);
      safe("Shield numbers on quit", () => lazy.AsyncShutdown.profileBeforeChange.addBlocker("DadsFam Shield: numbers", () => this.task.finalize()));
    })();
    return this.ready;
  },

  prune() {
    const days = Object.keys(this.data.days).sort(), hostDays = Object.keys(this.data.hosts).sort();
    const oldest = dayOf(Date.now() - DAYS_KEPT * 86400000), oldestHosts = dayOf(Date.now() - HOST_DAYS_KEPT * 86400000);
    for (const d of days) if (d < oldest || !/^\d{4}-\d\d-\d\d$/.test(d)) delete this.data.days[d];
    for (const d of hostDays) if (d < oldestHosts || !/^\d{4}-\d\d-\d\d$/.test(d)) delete this.data.hosts[d];
  },

  add(e) {
    if (!this.task) { this.early.push(e); this.load(); return; }
    const day = dayOf(e.t);
    const counts = (this.data.days[day] ||= zero());
    counts[e.kind] = (counts[e.kind] || 0) + 1;
    if (e.host) {
      const hosts = (this.data.hosts[day] ||= {});
      if (hosts[e.host]) hosts[e.host][0]++;
      else if (Object.keys(hosts).length < HOSTS_PER_DAY) hosts[e.host] = [1, e.kind];
    }
    if (!this.lastPrune || this.lastPrune != day) { this.lastPrune = day; this.prune(); }
    this.task.arm();
  },

  async write() {
    await IOUtils.writeJSON(this.path(), this.data, { tmpPath: this.path() + ".tmp" });
  },

  sum(fromDay, toDay = dayOf()) {
    const out = zero();
    for (const [d, c] of Object.entries(this.data.days)) {
      if (d < fromDay || d > toDay) continue;
      for (const k of KINDS) out[k] += c[k] || 0;
    }
    return out;
  },
};

/* ---------------------------------------------------------------- what kind ---------------------------------------------------------------- */

const kindOfHost = new Map();        // host -> kind from the engine's lists, or "" when it is on none of them

function listKind(uri) {
  const host = uri.host;
  if (kindOfHost.has(host)) return Promise.resolve(kindOfHost.get(host));
  return new Promise(done => {
    const finish = kind => {
      if (kindOfHost.size > 3000) kindOfHost.clear();
      kindOfHost.set(host, kind);
      done(kind);
    };
    try {
      const classifier = Cc["@mozilla.org/url-classifier/dbservice;1"].getService(Ci.nsIURIClassifier);
      classifier.asyncClassifyLocalWithTables(uri, TABLES, [], [], {
        onClassifyComplete(code, lists) {
          const found = String(lists || "");
          finish(LISTS.find(([part]) => found.includes(part))?.[1] || "");
        },
      });
    } catch (e) {
      finish("");
    }
  });
}

/** True when the engine's DNS cache holds 0.0.0.0 for this name: Shield (or another DNS blocker) blocked it. Only the cache
 * is read (RESOLVE_OFFLINE), nothing is asked again. A private window's request may be kept in the cache without its private
 * mark, so the plain entry is looked at too. */
function cachedAnswer(host, attrs) {
  return new Promise(done => {
    try {
      Services.dns.asyncResolve(host, Ci.nsIDNSService.RESOLVE_TYPE_DEFAULT, Ci.nsIDNSService.RESOLVE_OFFLINE, null, {
        onLookupComplete(request, record, status) {
          if (!Components.isSuccessCode(status)) { done(null); return; }
          const addrs = [];
          try {
            const r = record.QueryInterface(Ci.nsIDNSAddrRecord);
            while (r.hasMore()) addrs.push(r.getNextAddrAsString());
          } catch (e) {}
          done(addrs);
        },
      }, Services.tm.mainThread, attrs);
    } catch (e) {
      done(null);           // not in the cache (the engine says so by throwing NS_ERROR_OFFLINE)
    }
  });
}

async function dnsBlocked(host, attrs) {
  for (const a of [attrs || {}, {}]) {
    const addrs = await cachedAnswer(host, a);
    if (addrs) return addrs.length > 0 && addrs.every(x => x == "0.0.0.0" || x == "::");
    if (!attrs) break;
  }
  return false;
}

function shieldName() {
  const mode = pref.int("network.trr.mode");
  let host = "";
  try { host = Services.io.newURI(pref.str("network.trr.uri")).host; } catch (e) {}
  return (mode == 2 || mode == 3) && /(^|\.)(dadsfam|adsoff)\.co\.za$/.test(host) ? "AdsOff Shield" : "DNS blocking";
}

function addonName(id) {
  if (id == UBO) return "uBlock Origin";
  if (id == "webcompat@mozilla.org") return "Tracker blocking";
  return safe("add-on name", () => WebExtensionPolicy.getByID(id)?.name, "") || "An add-on";
}

/* ---------------------------------------------------------------- counting ---------------------------------------------------------------- */

const watchers = new Set();
const seenChannels = new Set();
let changed = new Set(), soon = null;

function tell(browser) {
  changed.add(browser);
  if (soon) return;
  soon = Cc["@mozilla.org/timer;1"].createInstance(Ci.nsITimer);
  soon.initWithCallback(() => {
    soon = null;
    const which = changed;
    changed = new Set();
    for (const fn of watchers) safe("Shield watcher", () => fn(which));
  }, 120, Ci.nsITimer.TYPE_ONE_SHOT);
}

/** Where a request belongs: the tab, the page in it, and whether it was the page itself. */
function placeOf(channel) {
  const li = channel.loadInfo;
  if (!li?.browsingContextID) return null;
  const bc = BrowsingContext.get(li.browsingContextID);
  const browser = bc?.top?.embedderElement;
  if (!browser || browser.localName != "browser" || !(browser.documentGlobal ?? browser.ownerGlobal)?.gBrowser) return null;   // ownerGlobal is called documentGlobal since 160
  const whole = li.externalContentPolicyType == Ci.nsIContentPolicy.TYPE_DOCUMENT && !bc.parent;
  let key = 0;
  if (!whole) key = safe("page", () => WindowGlobalParent.getByInnerWindowId(li.innerWindowID)?.topWindowContext?.innerWindowId, 0) || 0;
  return { browser, whole, key, from: whole ? browser.innerWindowID : 0,      // "from": the page shown when it happened
    private: li.originAttributes?.privateBrowsingId > 0, preload: PRELOADS.has(li.internalContentPolicyType) };
}

function pageFor(place) {
  const t = tabOf(place.browser);
  if (place.whole) {                     // the page itself was stopped: what comes in its place shows it
    t.pending = newPage(0);
    t.pending.from = place.from;
    return t.pending;
  }
  if (!place.key) return null;
  let page = t.pages.get(place.key);
  if (!page) {
    page = newPage(place.key);
    t.pages.set(place.key, page);
  }
  return page;
}

function short(spec) {
  return spec.length > 300 ? spec.slice(0, 297) + "…" : spec;
}

async function count(channel, uri, kind, who, place, listsDecide) {
  if (listsDecide) kind = (await listKind(uri)) || kind;
  const page = pageFor(place);
  if (!page) return;
  const url = uri.spec;
  if (!place.whole) {
    const waiting = page.preloads.get(url) || 0;
    if (!place.preload && waiting) {        // the real request of something whose early look was already counted
      page.preloads.set(url, waiting - 1);
      return;
    }
    if (place.preload) page.preloads.set(url, waiting + 1);
  }
  let host = "";
  try { host = uri.host.replace(/^www\./, ""); } catch (e) {}
  const entry = { t: Date.now(), url: short(url), host, kind, who, whole: place.whole };
  page.entries.unshift(entry);
  if (page.entries.length > ENTRIES_PER_PAGE) page.entries.length = ENTRIES_PER_PAGE;
  page.counts[kind]++;
  page.total++;
  if (kind == "scam" || place.whole) page.danger = true;       // a whole page stopped: the site itself is on a block list
  if (!place.private) store.add(entry);
  blocked.lastCounted = entry;
  tell(place.browser);
}

function ended(channel) {
  const status = channel.status;
  if (Components.isSuccessCode(status)) return;
  const id = channel.channelId;
  if (seenChannels.has(id)) return;
  const li = channel.loadInfo, reason = li.requestBlockingReason;
  let addon = null;
  if (reason == BY_ADDON || status == Cr.NS_ERROR_ABORT) {
    try { addon = channel.QueryInterface(Ci.nsIPropertyBag).getProperty("cancelledByExtension"); } catch (e) {}
  }
  const known = REASONS[reason];
  if (!addon && !known && !DNS_FAILS.has(status)) return;
  const place = placeOf(channel);
  if (!place) return;
  seenChannels.add(id);
  if (seenChannels.size > 2000) for (const old of seenChannels) { seenChannels.delete(old); if (seenChannels.size < 1500) break; }
  const uri = channel.URI;
  if (addon) return void count(channel, uri, "advert", addonName(addon), place, true).catch(e => note("Shield count", e));
  if (known) {
    const [kind, who] = known;
    return void count(channel, uri, kind, who == "safe" ? "Scam protection" : "Tracker blocking", place, reason == 2004).catch(e => note("Shield count", e));
  }
  let host = "";
  try { host = uri.host; } catch (e) { return; }
  dnsBlocked(host, li.originAttributes).then(yes => yes && count(channel, uri, "advert", shieldName(), place, true))
    .catch(e => note("Shield count", e));
}

const observer = {
  observe(subject, topic) {
    if (topic == "browser:purge-session-history") { safe("Shield clear", () => blocked.forgetAddresses()); return; }
    if (subject instanceof Ci.nsIHttpChannel) safe("Shield count", () => ended(subject));
  },
};

/* Swapped for a harmless stand-in: the add-on (uBlock, or the engine's SmartBlock) redirects the request to a file of its own. */
const SINK = {
  classID: Components.ID("{3c1f0a52-8d2e-4f61-9b3a-6e5d7c2a9f14}"),
  contractID: "@dadsfam.co.za/shield-redirects;1",
  classDescription: "DadsFam Shield: counts requests swapped for a stand-in",
  QueryInterface: ChromeUtils.generateQI(["nsIChannelEventSink", "nsIFactory"]),
  createInstance(iid) { return this.QueryInterface(iid); },
  asyncOnChannelRedirect(from, to, flags, callback) {
    try {
      const scheme = to.URI?.scheme;
      if ((scheme == "moz-extension" || scheme == "jar" || scheme == "data") && from instanceof Ci.nsIHttpChannel) {
        let addon = null;
        try { addon = from.QueryInterface(Ci.nsIPropertyBag).getProperty("redirectedByExtension"); } catch (e) {}
        const place = addon && !seenChannels.has(from.channelId) && placeOf(from);
        if (place) {
          seenChannels.add(from.channelId);
          count(from, from.URI, addon == "webcompat@mozilla.org" ? "tracker" : "advert", addonName(addon), place, true).catch(e => note("Shield count", e));
        }
      }
    } catch (e) {
      note("Shield redirects", e);
    }
    callback.onRedirectVerifyCallback(Cr.NS_OK);
  },
};

/* ---------------------------------------------------------------- uBlock's own list of trusted sites ---------------------------------------------------------------- */

const ubo = {
  registered: "",
  lines: null,

  actor() {
    const policy = WebExtensionPolicy.getByID(UBO);
    if (!policy?.active) return null;
    const page = `moz-extension://${policy.mozExtensionHostname}/background.html`;
    if (this.registered != page) {
      if (this.registered) safe("uBlock helper", () => ChromeUtils.unregisterWindowActor("DadsFamUbo"));
      ChromeUtils.registerWindowActor("DadsFamUbo", {
        parent: { esModuleURI: "resource://dadsfam/ui/actors/DadsFamUboParent.sys.mjs" },
        child: { esModuleURI: "resource://dadsfam/ui/actors/DadsFamUboChild.sys.mjs" },
        matches: [page],
        remoteTypes: ["extension"],
      });
      this.registered = page;
    }
    const { ExtensionParent } = ChromeUtils.importESModule("resource://gre/modules/ExtensionParent.sys.mjs");
    const bg = ExtensionParent.GlobalManager.getExtension(UBO)?.backgroundContext;
    return bg?.xulBrowser?.browsingContext?.currentWindowGlobal?.getActor("DadsFamUbo") || null;
  },

  async read() {
    const a = this.actor();
    if (!a) throw new Error("uBlock Origin isn't running");
    const answer = await a.sendQuery("Trusted", {});
    if (!Array.isArray(answer)) throw new Error("uBlock Origin didn't answer");
    return (this.lines = answer.map(String));
  },

  async write(lines) {
    const a = this.actor();
    if (!a) throw new Error("uBlock Origin isn't running");
    const answer = await a.sendQuery("Trusted", { lines });
    if (!Array.isArray(answer)) throw new Error("uBlock Origin didn't answer");
    return (this.lines = answer.map(String));
  },

  /** uBlock trusts a site when a line names it or a domain above it. Lines with a path or a pattern are left to uBlock. */
  covers(lines, host) {
    return (lines || []).some(l => /^[a-z0-9.-]+$/i.test(l) && (host == l || host.endsWith("." + l)));
  },
};

function siteOf(browser) {
  const uri = browser?.currentURI;
  if (!uri || !/^https?$/.test(uri.scheme)) return "";
  try { return uri.host; } catch (e) { return ""; }
}

/* ---------------------------------------------------------------- what others use ---------------------------------------------------------------- */

export const blocked = {
  KINDS,
  started: false,
  lastCounted: null,

  start() {
    if (this.started) return;
    this.started = true;
    for (const t of ["http-on-stop-request", "http-on-failed-opening-request", "browser:purge-session-history"]) Services.obs.addObserver(observer, t);
    safe("Shield redirects", () => {
      const reg = Components.manager.QueryInterface(Ci.nsIComponentRegistrar);
      if (!reg.isCIDRegistered(SINK.classID)) reg.registerFactory(SINK.classID, SINK.classDescription, SINK.contractID, SINK);
      Services.catMan.addCategoryEntry("net-channel-event-sinks", SINK.contractID, SINK.contractID, false, true);
    });
    store.load();
  },

  watch(fn) { watchers.add(fn); return () => watchers.delete(fn); },

  /** This page: { counts, total, danger, entries } (newest first), or null when nothing was stopped on it. */
  page(browser) { return pageNow(browser); },

  async numbers() {
    await store.load();
    const today = dayOf();
    return { today: store.sum(today, today), week: store.sum(mondayOf(), today) };
  },

  /** For the report page: every day of the last weeks, the addresses of this week, and the totals. */
  async report(days = 30) {
    await store.load();
    const today = dayOf(), list = [];
    for (let i = days - 1; i >= 0; i--) {
      const d = dayOf(Date.now() - i * 86400000);
      list.push({ day: d, counts: { ...zero(), ...(store.data.days[d] || {}) } });
    }
    const hosts = new Map(), monday = mondayOf();
    for (const [d, h] of Object.entries(store.data.hosts)) {
      if (d < monday) continue;
      for (const [host, [n, kind]] of Object.entries(h)) {
        const was = hosts.get(host);
        hosts.set(host, { host, n: (was?.n || 0) + n, kind: was?.kind || kind });
      }
    }
    return {
      days: list,
      today: store.sum(today, today),
      week: store.sum(monday, today),
      month: store.sum(dayOf(Date.now() - (days - 1) * 86400000), today),
      ever: store.sum("0000-00-00", today),
      since: Object.keys(store.data.days).sort()[0] || today,
      hosts: [...hosts.values()].sort((a, b) => b.n - a.n).slice(0, 15),
    };
  },

  total,

  async forgetAddresses() {
    await store.load();
    store.data.hosts = {};
    store.task?.arm();
  },

  async clear() {
    await store.load();
    store.data = { v: 1, days: {}, hosts: {} };
    await store.write();
    for (const fn of watchers) safe("Shield watcher", () => fn(new Set()));
  },

  /** Write the numbers now (tests, and before an update restarts the browser). */
  async flush() {
    await store.load();
    store.task?.disarm();
    await store.write();
  },

  /* ---- Shield on and off for one site ---- */

  site: siteOf,

  /** { site, off, engine, ubo } for the page in this browser. "ubo" is null when uBlock can't be asked. */
  async siteState(browser, fresh = false) {
    const site = siteOf(browser);
    if (!site) return { site: "", off: false, engine: false, ubo: null };
    const { ContentBlockingAllowList } = ChromeUtils.importESModule("moz-src:///toolkit/components/antitracking/ContentBlockingAllowList.sys.mjs");
    // The engine's list only knows web pages: for an error page or a page it can't place, its answer is "not on it".
    const engine = !!safe("tracker list exception", () => ContentBlockingAllowList.canHandle(browser) && ContentBlockingAllowList.includes(browser), false);
    let lines = ubo.lines;
    if (fresh || !lines) lines = await ubo.read().catch(() => null);
    const u = lines ? ubo.covers(lines, site) : null;
    return { site, engine, ubo: u, off: engine || !!u };
  },

  /** Turn blocking off (or back on) for the site in this browser, then load it again. */
  async setSite(browser, off) {
    const site = siteOf(browser);
    if (!site) throw new Error("this page isn't a web site");
    const { ContentBlockingAllowList } = ChromeUtils.importESModule("moz-src:///toolkit/components/antitracking/ContentBlockingAllowList.sys.mjs");
    if (ContentBlockingAllowList.canHandle(browser)) {
      const has = ContentBlockingAllowList.includes(browser);
      if (off && !has) ContentBlockingAllowList.add(browser);
      if (!off && has) ContentBlockingAllowList.remove(browser);
    }
    let uboDone = true;
    try {
      const lines = await ubo.read();
      const mine = l => l == site || (/^[a-z0-9.-]+$/i.test(l) && site.endsWith("." + l));
      const next = off ? (ubo.covers(lines, site) ? lines : [...lines, site]) : lines.filter(l => !mine(l));
      if (next.length != lines.length || next.some((l, i) => l != lines[i])) await ubo.write(next);
    } catch (e) {
      uboDone = false;
      note("uBlock trusted sites", e);
    }
    tabOf(browser).pages.clear();
    browser.reload();
    return { site, off, ubo: uboDone };
  },
};
