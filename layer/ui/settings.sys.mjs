/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Our part of Settings: a card for DadsFam Browser's own updates, at the top of the first page and of "About". The
 * engine's update box is hidden by pages.css: its updates are switched off, because ours bring the engine as well.
 *
 * Settings runs in the browser's own process, so this module reaches into it directly. If a later engine builds its
 * Settings differently and the place for the card isn't found, Settings stays as the engine made it. */

import { el, note, safe } from "resource://dadsfam/ui/util.sys.mjs";
import { updater, VERSION } from "resource://dadsfam/ui/updater.sys.mjs";
import { updates } from "resource://dadsfam/ui/updates.sys.mjs";

/** The first page of Settings, and the "About" page. */
const PANES = ["paneSync", "paneGeneral", "paneAbout"];
const RELEASES = "https://github.com/DadsFam/dadsfam-browser/releases";

function when(seconds) {
  if (!seconds) return "";
  const d = new Date(seconds * 1000), now = new Date();
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  return days == 0 ? `today at ${time}` : days == 1 ? `yesterday at ${time}` : `on ${d.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
}

function open(win, url) {
  const top = Services.wm.getMostRecentWindow("navigator:browser");
  if (top) top.openTrustedLinkIn(url, "tab");
}

/** What the card says and offers, for the state things are in now. */
function words() {
  const s = updater.state, rel = s.release;
  if (updates.state.ready || s.phase == "restart") {
    return { text: s.phase == "restart" ? s.message : "A newer version is in place. Restart the browser to use it. Your tabs come back.", kind: "warn", buttons: ["restart"] };
  }
  switch (s.phase) {
    case "checking": return { text: s.message, kind: "busy", buttons: ["check-off"] };
    case "downloading": case "installing": return { text: s.message, kind: "busy", buttons: [], progress: s.phase == "downloading" ? s.percent : null };
    case "found": return { text: s.message, kind: "new", buttons: s.manual ? ["page", "notes"] : ["update", "notes"] };
    case "problem": return { text: s.message, kind: "warn", buttons: ["check"] };
    default: {
      const at = when(updater.last);
      return { text: s.phase == "newest" || at ? `You have the newest version${at ? `. Checked ${at}` : ""}.` : "Not checked yet.", kind: "ok", buttons: ["check"] };
    }
  }
}

function build(doc) {
  const win = doc.defaultView;
  const status = el(doc, "p.df-update-status", { role: "status", "aria-live": "polite" });
  const bar = el(doc, "progress.df-update-progress", { max: "100", hidden: true });
  const buttons = el(doc, "div.df-update-buttons");
  const every = el(doc, "input", { type: "checkbox", id: "df-update-every" });
  every.checked = updater.every;
  every.addEventListener("change", () => { updater.every = every.checked; });
  const engine = el(doc, "div.df-update-engine");
  const card = el(doc, "section.df-update-card", { "aria-labelledby": "df-update-title", "data-dadsfam": "updates" },
    el(doc, "div.df-update-head", null,
      el(doc, "img.df-update-logo", { src: "chrome://branding/content/about-logo.svg", alt: "" }),
      el(doc, "div.df-update-names", null,
        el(doc, "div.df-update-title", { id: "df-update-title", role: "heading", "aria-level": "2" }, `DadsFam Browser ${VERSION}`),
        engine)),
    status, bar, buttons,
    el(doc, "label.df-update-every", { for: "df-update-every" }, every, el(doc, "span", null, "Look for DadsFam Browser updates every day")),
    el(doc, "p.df-update-fine", null,
      "Updates come from DadsFam's page on GitHub, and each one has to carry DadsFam's signature before it is installed. ",
      "The engine inside gets its security updates straight from Mozilla, by itself."));

  const make = {
    check: () => el(doc, "button.primary", { type: "button", onclick: () => updater.check() }, "Check now"),
    "check-off": () => el(doc, "button.primary", { type: "button", disabled: true }, "Check now"),
    update: () => el(doc, "button.primary", { type: "button", onclick: () => updater.go() }, "Update now"),
    restart: () => el(doc, "button.primary", { type: "button", onclick: () => updates.restart() }, "Restart now"),
    page: () => el(doc, "button.primary", { type: "button", onclick: () => open(win, updater.state.release?.page || RELEASES) }, "Open the DadsFam page"),
    notes: () => el(doc, "button", { type: "button", onclick: () => open(win, updater.state.release?.page || RELEASES) }, "What's new"),
  };
  card.paint = () => {
    const w = words();
    status.textContent = w.text;
    card.dataset.kind = w.kind;
    bar.hidden = w.progress == null;
    if (w.progress != null) bar.value = w.progress;
    const focused = buttons.contains(doc.activeElement);
    buttons.replaceChildren(...w.buttons.map(b => make[b]()));
    if (focused) buttons.querySelector("button:not([disabled])")?.focus();
    every.checked = updater.every;
    engine.textContent = updates.line().text;
  };
  card.paint();
  return card;
}

/** Puts the card into each page of Settings that should have it, and back again if the page draws itself anew. */
function place(win) {
  const doc = win.document;
  let placed = 0;
  for (const name of PANES) {
    const pane = doc.querySelector(`setting-pane[data-category="${name}"]`) || doc.querySelector(`#mainPrefPane > [data-category="${name}"]`);
    if (!pane) continue;
    const put = () => {
      if (pane.querySelector(":scope [data-dadsfam=updates]")) return;
      const header = pane.querySelector("moz-page-header");
      const card = build(doc);
      if (header?.parentNode) header.after(card);
      else pane.prepend(card);
    };
    put();
    new win.MutationObserver(() => safe("update card", put)).observe(pane, { childList: true, subtree: false });
    const section = pane.querySelector("moz-page-header")?.parentNode;
    if (section && section != pane) new win.MutationObserver(() => safe("update card", put)).observe(section, { childList: true });
    placed++;
  }
  if (!placed) return false;
  const paint = () => { for (const c of doc.querySelectorAll("[data-dadsfam=updates]")) safe("update card", () => c.paint()); };
  updater.listeners.add(paint);
  const timer = win.setInterval(paint, 60 * 1000);                    // "checked today at", and a restart that became due
  win.addEventListener("unload", () => { updater.listeners.delete(paint); win.clearInterval(timer); }, { once: true });
  return true;
}

export const settings = {
  /** A Settings page is opening. Its parts are drawn a moment after it loads, so look until they are there. */
  page(win) {
    let tries = 0;
    const look = () => {
      if (win.closed) return;
      if (safe("settings", () => place(win), false)) return;
      if (++tries < 40) win.setTimeout(look, 250);
      else note("settings", new Error("the place for the update card wasn't found"));
    };
    if (win.document.readyState == "complete") look();
    else win.addEventListener("load", () => win.setTimeout(look, 0), { once: true });
  },
};
