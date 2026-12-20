/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The address bar, the DadsFam way:
 *  - at its start, the live Shield badge: how much was stopped on this page, green when there was nothing to stop, red on a
 *    scam site. A click opens Shield.
 *  - safety in plain words ("Secure", "Not secure") where other browsers draw a padlock;
 *  - the address itself with the site's name in bold and the rest of it quieter, while nobody is typing in it. */

import { blocked } from "resource://dadsfam/ui/blocked.sys.mjs";
import { BASE, el, safe, xul } from "resource://dadsfam/ui/util.sys.mjs";

const WEB = /^https?$/;
const NAMES = { advert: ["advert", "adverts"], tracker: ["tracker", "trackers"], social: ["social tracker", "social trackers"],
  fingerprinter: ["fingerprinter", "fingerprinters"], cryptominer: ["cryptominer", "cryptominers"], scam: ["scam site", "scam sites"] };

/** What the Shield badge says for the page in this browser. */
export function badgeState(browser, siteOff) {
  const page = blocked.page(browser);
  const uri = browser?.currentURI, web = !!uri && WEB.test(uri.scheme);
  const n = page?.total || 0;
  if (page?.danger) return { level: "danger", n, words: `Shield stopped a dangerous site here${n > 1 ? `, and ${n - 1} more` : ""}` };
  if (!web) return { level: "ours", n: 0, words: "Shield: nothing to block on this page" };
  if (siteOff) return { level: "off", n: 0, words: "Shield is off on this site" };
  if (!n) return { level: "safe", n: 0, words: "Shield: nothing needed stopping on this page" };
  const kinds = Object.entries(page.counts).filter(([, c]) => c).sort((a, b) => b[1] - a[1]);
  const said = kinds.slice(0, 2).map(([k, c]) => `${c} ${NAMES[k][c == 1 ? 0 : 1]}`).join(", ");
  return { level: "blocked", n, words: `Shield stopped ${n == 1 ? "1 thing" : n + " things"} on this page: ${said}${kinds.length > 2 ? " and more" : ""}` };
}

/** "Secure", "Not secure"... and how it should look, from what the engine itself decided about the page. */
export function safetyWords(win) {
  const box = win.document.getElementById("trust-icon-container");
  const browser = win.gBrowser.selectedBrowser;
  const shown = win.gBrowser.currentURI, came = browser.documentURI?.spec || "";
  const c = box?.classList;
  if (!c || !shown) return null;
  if (came.startsWith("about:certerror") || came.startsWith("about:httpsonlyerror")) return ["Not secure", "bad"];
  if (came.startsWith("about:blocked")) return ["Dangerous", "bad"];
  if (came.startsWith("about:neterror")) return ["Not connected", "warn"];
  if (c.contains("chickletShown")) return ["DadsFam", "ours"];
  if (shown.schemeIs("file")) return ["This computer", "plain"];
  if (shown.schemeIs("moz-extension")) return ["Add-on", "plain"];
  if (!WEB.test(shown.scheme)) return null;          // data:, blob:, view-source: and the like: nothing to say in one word
  if (c.contains("warning") && c.contains("secure")) return ["Your exception", "warn"];
  if (c.contains("secure") || c.contains("scanning") || c.contains("breached")) return ["Secure", "good"];
  if (c.contains("insecure") && (shown.schemeIs("http") || shown.schemeIs("https"))) return ["Not secure", "bad"];
  return null;
}

/** The parts of the address as it stands in the bar: [before, site, after], or null when it isn't a web address. */
export function addressParts(value, uri) {
  if (!value || !uri || !WEB.test(uri.scheme)) return null;
  let host = "";
  try { host = uri.displayHost || uri.host; } catch (e) { return null; }
  if (!host) return null;
  const at = value.indexOf(host);
  if (at < 0 || at > 12 || /\s/.test(value.slice(0, at))) return null;
  let before = value.slice(0, at), site = host;
  if (site.startsWith("www.") && site.length > 4) { before += "www."; site = site.slice(4); }
  return [before, site, value.slice(at + host.length)];
}

function badge(win) {
  const doc = win.document, box = doc.querySelector("#urlbar .urlbar-input-container");
  if (!box || doc.getElementById("dadsfam-shield-badge")) return null;
  const b = el(doc, "button", { id: "dadsfam-shield-badge", type: "button", "df-level": "safe", "aria-haspopup": "dialog" },
    el(doc, "img", { class: "df-badge-icon", src: `${BASE}icons/shield-check.svg`, alt: "", draggable: "false" }),
    el(doc, "span", { class: "df-badge-count", "aria-hidden": "true" }));
  // The address bar takes a press anywhere inside it as "start typing". This button is not a place to type.
  b.addEventListener("mousedown", ev => { ev.stopPropagation(); if (ev.button == 0) ev.preventDefault(); });
  b.addEventListener("click", ev => { ev.stopPropagation(); safe("Shield from the address bar", () => win.DadsFam?.parts.shield?.open(win, b)); });
  b.addEventListener("keydown", ev => { if (ev.key == " " || ev.key == "Enter") ev.stopPropagation(); });
  box.prepend(b);
  return b;
}

function addressLook(win) {
  const doc = win.document, urlbar = win.gURLBar, inputBox = doc.querySelector("#urlbar .urlbar-input-box");
  if (!urlbar || !inputBox || doc.getElementById("dadsfam-url")) return () => {};
  const line = el(doc, "div", { id: "dadsfam-url", "aria-hidden": "true" });
  inputBox.append(line);
  let padded = false, last = "";
  const update = () => {
    const parts = addressParts(urlbar.value, win.gBrowser.currentURI);
    const key = parts ? parts.join("\u0001") : "";
    if (key == last) return;
    last = key;
    inputBox.toggleAttribute("df-url", !!parts);
    if (!parts) { line.replaceChildren(); return; }
    if (!padded) {
      padded = true;
      safe("address padding", () => { line.style.paddingInlineStart = win.getComputedStyle(urlbar.inputField).paddingInlineStart; });
    }
    line.replaceChildren(el(doc, "span", { class: "df-u-before" }, parts[0]), el(doc, "span", { class: "df-u-host" }, parts[1]),
      el(doc, "span", { class: "df-u-rest" }, parts[2]));
  };
  // The engine paints the address again whenever it changes. Ours follows.
  if (typeof urlbar.formatValue == "function") {
    const format = urlbar.formatValue;
    urlbar.formatValue = function (...args) {
      const r = format.apply(this, args);
      safe("address", update);
      return r;
    };
  }
  return update;
}

function safety(win) {
  const doc = win.document, box = doc.getElementById("trust-icon-container");
  if (!box) return () => {};
  let word = doc.getElementById("dadsfam-safety");
  if (!word) {
    word = xul(doc, "label", { id: "dadsfam-safety", class: "dadsfam-safety", crop: "end" });
    box.append(word);
  }
  const set = () => {
    const w = safetyWords(win);
    word.setAttribute("value", w?.[0] || "");
    word.hidden = !w;
    if (w) box.setAttribute("df-tone", w[1]); else box.removeAttribute("df-tone");
  };
  new win.MutationObserver(() => safe("safety words", set)).observe(box, { attributes: true, attributeFilter: ["class"] });
  return set;
}

/** The site's details pop-up: one more line, about this page in Shield, which opens Shield itself. */
function trustPanelLine(win) {
  win.addEventListener("popupshowing", ev => {
    if (ev.target.id != "trustpanel-popup") return;
    safe("site details", () => {
      const doc = win.document, section = doc.getElementById("trustpanel-header-section");
      if (!section) return;
      let row = doc.getElementById("dadsfam-trust-shield");
      if (!row) {
        row = xul(doc, "toolbarbutton", { id: "dadsfam-trust-shield", class: "subviewbutton subviewbutton-nav", image: `${BASE}icons/shield.svg` });
        row.addEventListener("command", () => {
          ev.target.hidePopup?.();
          win.DadsFam?.parts.shield?.open(win, doc.getElementById("dadsfam-shield-badge"));
        });
        const before = doc.getElementById("trustpanel-clear-cookies-footer");
        if (before) before.before(row); else section.append(row);
      }
      const s = badgeState(win.gBrowser.selectedBrowser, false);
      row.setAttribute("label", s.level == "blocked" || s.level == "danger" ? s.words.replace(/:.*$/, "") : "Shield on this page");
    });
  }, true);
}

const siteOff = new Map();         // site -> true while Shield is off on it, as far as we know

export const address = {
  siteOff,

  /** Shield was switched on or off for a site: every badge that shows it looks again. */
  siteChanged(site, off) {
    if (off) siteOff.set(site, true); else siteOff.delete(site);
    for (const fn of this.windows) safe("Shield badge", fn);
  },

  windows: new Set(),

  ready(win) {
    const doc = win.document;
    const b = safe("Shield badge", () => badge(win));
    const update = safe("address", () => addressLook(win), () => {}) || (() => {});
    const words = safe("safety words", () => safety(win), () => {}) || (() => {});
    safe("site details", () => trustPanelLine(win));
    let shown = 0, bump = null;
    const paint = () => {
      if (!b) return;
      const browser = win.gBrowser.selectedBrowser;
      const site = blocked.site(browser);
      const s = badgeState(browser, site && siteOff.get(site));
      b.setAttribute("df-level", s.level);
      b.setAttribute("aria-label", s.words);
      b.title = s.words;
      b.querySelector(".df-badge-count").textContent = s.level == "blocked" || (s.level == "danger" && s.n > 1) ? String(s.n) : "";
      b.querySelector(".df-badge-icon").src = `${BASE}icons/${{ safe: "shield-check", blocked: "shield-solid", danger: "shield-alert", off: "shield-off", ours: "shield" }[s.level]}.svg`;
      if (s.n > shown && !win.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        b.setAttribute("df-bump", "");
        win.clearTimeout(bump);
        bump = win.setTimeout(() => b.removeAttribute("df-bump"), 180);
      }
      shown = s.n;
    };
    const look = () => {
      shown = 0;
      paint();
      words();
      update();
      const browser = win.gBrowser.selectedBrowser, site = blocked.site(browser);
      // Whether Shield is off here is asked again for each site: only uBlock knows its own list of trusted sites.
      if (site) blocked.siteState(browser).then(st => {
        const was = !!siteOff.get(site);
        if (st.off != was) { if (st.off) siteOff.set(site, true); else siteOff.delete(site); }
        if (blocked.site(win.gBrowser.selectedBrowser) == site) paint();
      }).catch(() => {});
    };
    const stop = blocked.watch(changed => { if (!changed.size || changed.has(win.gBrowser.selectedBrowser)) paint(); });
    this.windows.add(paint);
    win.gBrowser.tabContainer.addEventListener("TabSelect", () => safe("address", look));
    win.gBrowser.addProgressListener({
      QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
      onLocationChange(progress) { if (progress.isTopLevel) safe("address", look); },
      onSecurityChange() { safe("safety words", words); },
      onStateChange() {}, onProgressChange() {}, onStatusChange() {}, onContentBlockingEvent() {},
    });
    win.addEventListener("unload", () => { stop(); this.windows.delete(paint); }, { once: true });
    look();
    doc.documentElement.setAttribute("dadsfam-address", "");
  },

  /** Used by the tests: what the badge of this window shows. */
  badgeNow(win) {
    const b = win.document.getElementById("dadsfam-shield-badge");
    return b ? { level: b.getAttribute("df-level"), count: b.querySelector(".df-badge-count").textContent, words: b.getAttribute("aria-label") } : null;
  },
};
