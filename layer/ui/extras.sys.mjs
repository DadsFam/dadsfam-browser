/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Small touches in the window: the word beside the address, which rail button is "on", and the loading line. */

import { besideRail, el, safe, START, xul } from "resource://dadsfam/ui/util.sys.mjs";

const SIDEBARS = { viewBookmarksSidebar: "dadsfam-bookmarks-button", viewHistorySidebar: "dadsfam-history-button" };

/** "Secure" in words beside the address. The engine itself only says something when a page is not secure. */
function chip(win) {
  const box = win.document.getElementById("trust-icon-container");
  if (!box || win.document.getElementById("dadsfam-chip")) return;
  const word = xul(win.document, "label", { id: "dadsfam-chip", value: "Secure", crop: "end" });
  (win.document.getElementById("trust-label") || box.lastChild).after(word);
}

/** Light up Bookmarks or History while its list is open beside the page, and Home on the start page. */
function railState(win) {
  const doc = win.document, box = doc.getElementById("sidebar-box");
  const mark = (id, on) => doc.getElementById(id)?.toggleAttribute("df-on", !!on);
  const sidebars = () => {
    const open = win.SidebarController?.isOpen ? win.SidebarController.currentID : "";
    for (const [cmd, id] of Object.entries(SIDEBARS)) mark(id, open == cmd);
  };
  if (box) new win.MutationObserver(() => safe("rail state", sidebars)).observe(box, { attributes: true, attributeFilter: ["hidden", "sidebarcommand"] });
  sidebars();
  const home = () => {
    const at = win.gBrowser.currentURI?.spec || "";
    const start = at.split("?")[0] == START;
    mark("home-button", start);
    doc.documentElement.toggleAttribute("dadsfam-start", start);
    secure();
  };
  /* The word "Secure" needs three things: the address, the connection, and a page that really came from there. A warning
     page has the address of the site in the address bar too, but nothing of it was shown. */
  const secure = () => {
    const page = win.gBrowser.selectedBrowser, came = page.documentURI?.spec || "";
    const safely = !!(win.gBrowser.securityUI?.state & Ci.nsIWebProgressListener.STATE_IS_SECURE);
    doc.documentElement.toggleAttribute("dadsfam-https", safely && came.startsWith("https://") && !!page.currentURI?.schemeIs("https"));
  };
  win.gBrowser.addProgressListener({
    QueryInterface: ChromeUtils.generateQI(["nsIWebProgressListener", "nsISupportsWeakReference"]),
    onLocationChange() { safe("rail state", home); },
    onSecurityChange() { safe("secure word", secure); },
    onStateChange() { safe("secure word", secure); },
    onProgressChange() {}, onStatusChange() {}, onContentBlockingEvent() {},
  });
  home();
}

/** Tabs at the top or down the side (Settings > Tabs and browsing). The stylesheet needs to know. */
function tabsDownTheSide(win) {
  const name = "sidebar.verticalTabs";
  const set = () => win.document.documentElement.toggleAttribute("dadsfam-vertical", Services.prefs.getBoolPref(name, false));
  Services.prefs.addObserver(name, set);
  win.addEventListener("unload", () => Services.prefs.removeObserver(name, set), { once: true });
  set();
}

/** A thin line under the address row while a page loads. The stylesheet does the moving. */
function loadingLine(win) {
  const bar = win.document.getElementById("nav-bar");
  if (!bar || win.document.getElementById("dadsfam-loading")) return;
  const line = el(win.document, "div", { id: "dadsfam-loading", "aria-hidden": "true" });
  bar.append(line);
  const set = () => line.toggleAttribute("busy", win.gBrowser.selectedTab.hasAttribute("busy"));
  win.gBrowser.tabContainer.addEventListener("TabSelect", set);
  win.gBrowser.tabContainer.addEventListener("TabAttrModified", ev => { if (ev.target.selected && ev.detail.changed.includes("busy")) set(); });
  set();
}

/** Pop-ups of the engine that belong to a button on the rail (Downloads, for one) open beside the rail, like our own. */
function railPopups(win) {
  const P = win.XULPopupElement.prototype, open = P.openPopup;
  P.openPopup = function (anchor, options, ...rest) {
    if (this.localName == "panel" && !this.classList.contains("df-panel") && anchor?.closest?.("#dadsfam-rail")) {
      const button = anchor.closest(".toolbarbutton-1, toolbaritem") || anchor;
      return open.call(this, button, { ...besideRail(button), triggerEvent: options?.triggerEvent ?? rest.at(-1) ?? null });
    }
    return open.call(this, anchor, options, ...rest);
  };
}

/** "Saved to bookmarks" points at the menu button when the engine finds no better place. We have one: Bookmarks on the rail. */
function savedWhere(win) {
  const hints = win.ConfirmationHint;
  if (typeof hints?.show != "function") return;
  const show = hints.show;
  hints.show = function (anchor, message, ...rest) {
    const better = message == "confirmation-hint-page-bookmarked" && anchor?.id == "PanelUI-menu-button" && win.document.getElementById("dadsfam-bookmarks-button");
    return show.call(this, better || anchor, message, ...rest);
  };
}

/** The bookmarks row on the start page: nothing to show there means no row, instead of a line of advice. */
function bookmarksRow(win) {
  const bar = win.document.getElementById("PersonalToolbar"), advice = win.document.getElementById("personal-toolbar-empty");
  if (!bar || !advice) return;
  const look = () => win.document.documentElement.toggleAttribute("dadsfam-no-bookmarks", !advice.hidden);
  new win.MutationObserver(() => safe("bookmarks row", look)).observe(advice, { attributes: true, attributeFilter: ["hidden"] });
  look();
}

export const extras = {
  ready(win) {
    safe("pop-ups beside the rail", () => railPopups(win));
    safe("bookmarks row", () => bookmarksRow(win));
    safe("saved hint", () => savedWhere(win));
    safe("secure word", () => chip(win));
    safe("rail state", () => railState(win));
    safe("tabs down the side", () => tabsDownTheSide(win));
    safe("loading line", () => loadingLine(win));
  },
};
