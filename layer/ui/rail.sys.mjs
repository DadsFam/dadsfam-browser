/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The rail: the strip down the left side of the window.
 *
 * It is a real toolbar of the engine, so "Customise toolbar" works on it: buttons, add-on buttons too, can be dragged in
 * and out. The main menu button is the engine's own button, moved to the top of the rail, so update badges and everything
 * else that points at it keep working.
 *
 * The engine doesn't listen to each of its toolbar buttons. It listens in one place, #navigator-toolbox, and puts the same
 * listeners on #widget-overflow (the pop-up for buttons that don't fit). The rail stands outside that box, so in 2.0.0 a
 * click on Downloads or Home on the rail reached nobody. ears() gives the rail those same listeners. */

import { note, safe, topWindow, xul } from "resource://dadsfam/ui/util.sys.mjs";

const ID = "dadsfam-rail";
const DEFAULTS = ["home-button", "dadsfam-shield-button", "dadsfam-passwords-button", "downloads-button",
  "dadsfam-bookmarks-button", "dadsfam-history-button", "spring", "preferences-button"];

let CUI = null;
let widgetsMade = false;

function windowOf(ev) {
  return ev?.target?.ownerDocument?.defaultView || topWindow();
}

/** Buttons of ours that can stand on any toolbar. */
const WIDGETS = [
  { id: "dadsfam-shield-button", label: "Shield", tooltiptext: "Is DadsFam Shield protecting this browser?",
    click: (win, node) => win.DadsFam?.parts.shield?.open(win, node) },
  { id: "dadsfam-passwords-button", label: "Passwords", tooltiptext: "Your saved passwords",
    click: (win, node) => win.DadsFam?.parts.passwords?.open(win, node) },
  { id: "dadsfam-bookmarks-button", label: "Bookmarks", tooltiptext: "Show your bookmarks beside the page",
    click: win => sidebar(win, "viewBookmarksSidebar") },
  { id: "dadsfam-history-button", label: "History", tooltiptext: "Show the pages you visited beside the page",
    click: win => sidebar(win, "viewHistorySidebar") },
];

function sidebar(win, id) {
  win.SidebarController.toggle(id);
}

function makeWidgets() {
  if (widgetsMade) return;
  widgetsMade = true;
  for (const w of WIDGETS) {
    safe(`button ${w.id}`, () => CUI.createWidget({
      id: w.id, type: "button", label: w.label, tooltiptext: w.tooltiptext, defaultArea: ID, localized: false,
      onCommand(ev) {
        const win = windowOf(ev);
        safe(w.id, () => w.click(win, win.document.getElementById(w.id)));
      },
    }));
  }
}

/** The events that the engine handles for its toolbar buttons in one place (navigator-toolbox.js). */
const HEARD = ["command", "mousedown", "mouseup", "click", "keypress", "dragenter", "dragover", "dragleave", "drop", "popupshowing"];

/** The listeners that the engine put on both #navigator-toolbox and #widget-overflow, put on the rail as well. Those are
 * exactly its toolbar button handlers, whatever they are called in this engine. Returns how many there were. */
function ears(win, bar) {
  const doc = win.document;
  const box = doc.getElementById("navigator-toolbox"), more = doc.getElementById("widget-overflow");
  if (!box || !more) return 0;
  const key = i => `${i.type} ${i.capturing}`;
  const onBoth = new Map();
  for (const i of Services.els.getListenerInfoFor(more)) {
    if (HEARD.includes(i.type) && typeof i.listenerObject == "function") onBoth.set(i.listenerObject, [...(onBoth.get(i.listenerObject) || []), key(i)]);
  }
  let n = 0;
  for (const i of Services.els.getListenerInfoFor(box)) {
    const fn = i.listenerObject;
    if (!HEARD.includes(i.type) || typeof fn != "function" || !onBoth.get(fn)?.includes(key(i))) continue;
    bar.addEventListener(i.type, fn, i.capturing);
    n++;
  }
  return n;
}

/** Only when an engine has moved its handlers somewhere else: the two engine buttons that are on the rail from the start.
 * They are handled here and go no further, so that a handler higher up can't open the same panel a second time. */
function ownEars(win, bar) {
  const act = (ev, sel, fn) => {
    const b = ev.target.closest?.(sel);
    if (!b || b.closest("#" + ID) != bar || ev.defaultPrevented) return;
    safe(sel, () => fn(ev));
    ev.stopPropagation();
  };
  bar.addEventListener("mousedown", ev => { if (ev.button == 0) act(ev, "#downloads-button", e => win.DownloadsIndicatorView.onCommand(e)); }, true);
  bar.addEventListener("click", ev => { if (ev.button != 2) act(ev, "#home-button", e => win.BrowserCommands.home(e)); }, true);
  bar.addEventListener("keypress", ev => {
    if (ev.key != "Enter" && ev.key != " ") return;
    act(ev, "#downloads-button", e => win.DownloadsIndicatorView.onCommand(e));
    act(ev, "#home-button", e => win.BrowserCommands.home(e));
  }, true);
}

/** One stop for the Tab key, then the arrow keys from button to button, the way the engine's own toolbars work. */
function keys(win, bar) {
  const doc = win.document;
  const items = () => [...bar.querySelectorAll("toolbarbutton, [role=button]")].filter(b =>
    !b.disabled && b.getAttribute("keyNav") != "false" && b.closest("toolbarpaletteitem") == null && b.getBoundingClientRect().height > 0);
  const rove = to => { for (const b of items()) b.setAttribute("tabindex", b == to ? "0" : "-1"); };
  bar.setAttribute("aria-orientation", "vertical");
  bar.addEventListener("focusin", ev => { if (items().includes(ev.target)) rove(ev.target); });
  bar.addEventListener("keydown", ev => {
    if (ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    const all = items(), at = all.indexOf(doc.activeElement);
    if (at < 0) return;
    const go = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[ev.key];
    if (go == null) return;
    const next = all[(go + all.length) % all.length];
    rove(next);
    next.focus({ focusVisible: true });
    ev.preventDefault();
  });
  rove(items()[0]);
}

export const rail = {
  ID,
  DEFAULTS,

  /** After the window is complete: the engine's handlers are there now. */
  ready(win) {
    const bar = win.document.getElementById(ID);
    if (!bar || bar.hasAttribute("df-ears")) return;
    const n = safe("rail listeners", () => ears(win, bar), 0);
    if (!n) {
      note("rail", new Error("the engine's toolbar handlers weren't found, so Downloads and Home are handled by us"));
      ownEars(win, bar);
    }
    bar.setAttribute("df-ears", String(n));
    safe("rail keys", () => keys(win, bar));
  },

  /** Called while a browser window is still being put together, or (late) when it is already open. True when the rail is
   *  in place. */
  build(win, late) {
    const doc = win.document;
    if (doc.getElementById(ID)) return true;
    const area = !!CUI?.areas.includes(ID);
    try {
      const menuButton = doc.getElementById("PanelUI-button");
      const toolbox = doc.getElementById("navigator-toolbox");
      const browser = doc.getElementById("browser");
      if (!menuButton || !toolbox || !browser) throw new Error("the engine's window looks different here");
      const items = xul(doc, "vbox", { id: ID + "-items" });
      const bar = xul(doc, "toolbar", { id: ID, class: "browser-toolbar", orient: "vertical", mode: "full",
        customizable: "true", customizationtarget: ID + "-items", context: "toolbar-context-menu", toolbarname: "Side rail",
        "aria-label": "Side rail", brighttext: "true" }, items);
      toolbox.before(bar);
      bar.prepend(menuButton);
      CUI = CUI || win.CustomizableUI ||
        ChromeUtils.importESModule("moz-src:///browser/components/customizableui/CustomizableUI.sys.mjs").CustomizableUI;
      makeWidgets();
      if (!CUI.areas.includes(ID)) CUI.registerArea(ID, { type: CUI.TYPE_TOOLBAR, defaultPlacements: DEFAULTS, defaultCollapsed: false });
      if (late) CUI.registerToolbarNode(bar);      // otherwise the engine does this itself, with all its other toolbars
      return true;
    } catch (e) {
      note("rail", e);
      this.takeOut(win, area);
      return false;
    }
  },

  /** Put everything back the way the engine had it. A registered area without its toolbar would upset the engine. */
  takeOut(win, areaWasThere) {
    const doc = win.document;
    if (areaWasThere) {                 // other windows use it: leave an empty one here
      if (!doc.getElementById(ID)) {
        doc.documentElement.append(xul(doc, "toolbar", { id: ID, customizable: "true", hidden: "true" }));
      }
    } else {
      safe("rail area", () => { if (CUI?.areas.includes(ID)) CUI.unregisterArea(ID); });   // keeps what people put on the rail
    }
    const menuButton = doc.getElementById("PanelUI-button");
    if (menuButton?.closest("#" + ID)) doc.getElementById("nav-bar")?.append(menuButton);
    if (!areaWasThere) doc.getElementById(ID)?.remove();
  },
};
