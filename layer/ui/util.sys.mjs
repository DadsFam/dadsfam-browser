/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Small helpers shared by the DadsFam window layer. */

export const BASE = "resource://dadsfam/";
export const START = BASE + "index.html";
export const WELCOME = BASE + "welcome.html";

/** Everything that went wrong in our own layer. The start check and the tests read this. */
export const problems = [];

export function note(where, e) {
  const text = `DadsFam ${where}: ${e}${e?.stack ? "\n" + e.stack : ""}`;
  if (problems.length < 50) problems.push(text);
  try { Cu.reportError(text); } catch (_) {}
}

/** Run fn. If it fails, write it down and carry on: our layer must never stop the browser. */
export function safe(where, fn, otherwise) {
  try {
    const r = fn();
    if (r && typeof r.catch == "function") return r.catch(e => { note(where, e); return otherwise; });
    return r;
  } catch (e) {
    note(where, e);
    return otherwise;
  }
}

export const pref = {
  bool(n, d = false) { try { return Services.prefs.getBoolPref(n, d); } catch (e) { return d; } },
  int(n, d = 0) { try { return Services.prefs.getIntPref(n, d); } catch (e) { return d; } },
  str(n, d = "") { try { return Services.prefs.getStringPref(n, d); } catch (e) { return d; } },
};

const HTML = "http://www.w3.org/1999/xhtml";

/** el(doc, "div.card.big", {title: "x", onclick: fn}, "text", childNode, ...) */
export function el(doc, what, props, ...kids) {
  const [tag, ...classes] = what.split(".");
  const e = doc.createElementNS(HTML, tag);
  if (classes.length) e.className = classes.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid);
  return e;
}

export function xul(doc, tag, attrs = {}, ...kids) {
  const e = doc.createXULElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v);
  e.append(...kids);
  return e;
}

/** One of our icons, drawn in the colour of the text around it. */
export function icon(doc, name) {
  return el(doc, "img.df-icon", { src: `${BASE}icons/${name}.svg`, alt: "", draggable: "false" });
}

export function eachBrowserWindow(fn) {
  for (const win of Services.wm.getEnumerator("navigator:browser")) {
    if (!win.closed && win.document?.documentElement?.hasAttribute("dadsfam")) safe("window", () => fn(win));
  }
}

export function topWindow() {
  return Services.wm.getMostRecentWindow("navigator:browser");
}

/** The shortcut of a <key>, as people write it: Ctrl+T. */
export function shortcut(win, keyId) {
  return safe("shortcut", () => {
    const key = keyId && win.document.getElementById(keyId);
    return key ? win.ShortcutUtils.prettifyShortcut(key) : "";
  }, "");
}

/** Run one of the engine's own commands or menu items by id. Says whether there was one to run. */
export function run(win, id) {
  const node = win.document.getElementById(id);
  if (!node || node.getAttribute("disabled") == "true") return false;
  node.doCommand();
  return true;
}

export function can(win, id) {
  const node = win.document.getElementById(id);
  return !!node && node.getAttribute("disabled") != "true" && !node.hidden;
}

/** A pop-up of ours: a XUL panel with plain HTML in it, opened beside whatever was clicked. */
export function panel(win, id, label) {
  const doc = win.document;
  let p = doc.getElementById(id);
  if (!p) {
    p = xul(doc, "panel", { id, type: "arrow", role: "dialog", class: "df-panel", "aria-label": label, orient: "vertical" },
      el(doc, "div.df-panel-body"));
    p.addEventListener("keydown", moveWithArrows);
    (doc.getElementById("mainPopupSet") || doc.body || doc.documentElement).append(p);
  }
  return p;
}

/** Where a pop-up belongs that was opened from the rail: just outside the rail, level with the button. The engine measures
 * from the picture inside a button, not from the button, so that difference is worked out here. */
export function besideRail(anchor) {
  const rail = anchor.closest("#dadsfam-rail").getBoundingClientRect(), button = anchor.getBoundingClientRect();
  const pic = [...anchor.querySelectorAll(".toolbarbutton-icon, .toolbarbutton-badge-stack")].map(p => p.getBoundingClientRect()).find(r => r.width) || button;
  const rtl = anchor.matches(":dir(rtl)");
  return { position: "topright topleft", x: Math.round((rtl ? pic.left - rail.left : rail.right - pic.right) + 8), y: Math.round(button.top - pic.top) };
}

export function openBeside(win, p, anchor, focus) {
  if (focus) {
    p.addEventListener("popupshown", () => p.querySelector("[autofocus], button")?.focus({ focusVisible: focus == "keys" }),
      { once: true });
  }
  if (anchor.closest("#dadsfam-rail")) return p.openPopup(anchor, besideRail(anchor));
  return p.openPopup(anchor.querySelector(".toolbarbutton-icon, .toolbarbutton-badge-stack") || anchor, "bottomright topright", 0, 6, false, false);
}

function moveWithArrows(ev) {
  const keys = { ArrowDown: 1, ArrowUp: -1, Home: "first", End: "last" };
  const go = keys[ev.key];
  if (!go || ev.target.matches?.("input, [role=radio]")) return;
  const all = [...ev.currentTarget.querySelectorAll("button:not([disabled]), a[href]")].filter(b => b.offsetParent);
  if (!all.length) return;
  const at = all.indexOf(ev.target.ownerDocument.activeElement);
  const next = go == "first" ? 0 : go == "last" ? all.length - 1 : (at + go + all.length) % all.length;
  all[next].focus({ focusVisible: true });
  ev.preventDefault();
}
