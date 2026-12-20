/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The DadsFam main menu. It opens from the logo at the top of the rail and replaces the engine's own menu panel. The
 * engine's panel stays where it was: if ours ever fails to open, that one opens instead. */

import { BASE, can, el, icon, note, openBeside, panel, pref, run, safe, shortcut } from "resource://dadsfam/ui/util.sys.mjs";
import { blocked } from "resource://dadsfam/ui/blocked.sys.mjs";
import { look } from "resource://dadsfam/ui/look.sys.mjs";
import { passwords } from "resource://dadsfam/ui/passwords.sys.mjs";
import { updates } from "resource://dadsfam/ui/updates.sys.mjs";
import { updater } from "resource://dadsfam/ui/updater.sys.mjs";

const ID = "dadsfam-menu";

/* ---- small building blocks ---- */

function row(m, name, text, act, { keys = "", more = false, off = false, sub = "", checked = null, stay = false } = {}) {
  const doc = m.doc;
  return el(doc, "button.df-item", {
    type: "button", disabled: off, onclick: () => m.pick(act, stay || more),
    "aria-haspopup": more ? "menu" : null, "aria-pressed": checked == null ? null : String(checked),
    "aria-keyshortcuts": keys || null,
  },
  typeof name == "string" ? icon(doc, name) : name,
  el(doc, "span.df-item-words", null, el(doc, "span.df-item-text", null, text), sub ? el(doc, "span.df-item-sub", null, sub) : null),
  checked == null ? null : el(doc, "span.df-switch", { "data-on": String(checked) }),
  keys ? el(doc, "span.df-keys", null, keys) : null,
  more ? icon(doc, "chevron-right") : null);
}

const line = m => el(m.doc, "div.df-line", { role: "separator" });
const title = (m, text) => el(m.doc, "div.df-title", null, text);

function pagePicture(m, url, fallback = "globe") {
  const img = el(m.doc, "img.df-favicon", { src: "page-icon:" + url, alt: "", draggable: "false" });
  img.addEventListener("error", () => { img.replaceWith(icon(m.doc, fallback)); }, { once: true });
  return img;
}

function site(url) {
  try { return new URL(url).host.replace(/^www\./, ""); } catch (e) { return ""; }
}

/* A few rows that belong together, on a card of their own. */
const group = (m, ...kids) => el(m.doc, "div.df-group", null, ...kids);

/* The top of the menu: a strip of the window's navy with our mark, and Shield's day in one line. */
function menuHead(m) {
  const { doc } = m;
  return el(doc, "div.df-menu-head", null,
    el(doc, "div.df-menu-brand", null, el(doc, "img.df-menu-logo", { src: BASE + "logo.svg", alt: "" }),
      el(doc, "span.df-menu-name", null, "DadsFam Browser")),
    shieldLine(m));
}

/* Shield at the top of the menu: what it stopped today, one click from the whole story. */
function shieldLine(m) {
  const { win, doc } = m;
  const sub = el(doc, "span.df-item-sub", null, "Counting what was stopped today…");
  const n = el(doc, "span.df-shield-line-n", { "aria-hidden": "true" });
  const b = el(doc, "button.df-shield-line", {
    type: "button",
    onclick: () => m.pick(() => {
      const badge = win.document.getElementById("dadsfam-shield-badge");
      win.DadsFam?.parts?.shield?.open(win, badge && badge.getBoundingClientRect().width ? badge : null);
    }),
  }, el(doc, "span.df-shield-line-tile", null, icon(doc, "shield-check")),
  el(doc, "span.df-item-words", null, el(doc, "span.df-item-text", null, "Shield is on"), sub), n, icon(doc, "chevron-right"));
  blocked.numbers().then(({ today }) => {
    const t = blocked.total(today);
    n.textContent = t.toLocaleString("en-ZA");
    sub.textContent = t == 1 ? "1 thing stopped today" : `${t.toLocaleString("en-ZA")} things stopped today`;
    b.title = sub.textContent;
  }).catch(e => note("menu: Shield numbers", e));
  return b;
}

/* ---- the pages of the menu ---- */

const pages = {
  main(m) {
    const { win, doc } = m, key = id => shortcut(win, id), page = win.gBrowser.currentURI;
    const isWeb = page && !page.schemeIs("about") && !page.schemeIs("chrome") && !page.schemeIs("resource");
    const tile = (name, text, keys, act, extra = "") => el(doc, "button.df-tile" + extra,
      { type: "button", onclick: () => m.pick(act), title: keys ? `${text} (${keys})` : text }, icon(doc, name), el(doc, "span", null, text));
    const tool = (name, text, act, off, keys) => el(doc, "button.df-tool",
      { type: "button", disabled: off, onclick: () => m.pick(act), title: keys ? `${text} (${keys})` : text }, icon(doc, name), el(doc, "span", null, text));
    return [
      menuHead(m),
      notices(m),
      account(m),
      el(doc, "div.df-tiles", null,
        tile("tab-add", "New tab", key("key_newNavigatorTab"), () => run(win, "cmd_newNavigatorTab"), ".df-primary"),
        tile("window-add", "New window", key("key_newNavigator"), () => run(win, "cmd_newNavigator")),
        tile("ghost", "Private window", key("key_privatebrowsing"), () => run(win, "Tools:PrivateBrowsing"))),
      zoom(m),
      el(doc, "div.df-tools", null,
        tool("page-search", "Find", () => run(win, "cmd_find"), !can(win, "cmd_find"), key("key_find")),
        tool("print", "Print", () => run(win, "cmd_print"), !can(win, "cmd_print"), key("printKb")),
        tool("save", "Save", () => run(win, "Browser:SavePage"), !can(win, "Browser:SavePage"), key("key_savePage")),
        tool("screenshot", "Picture", () => run(win, "Browser:Screenshot"), !can(win, "Browser:Screenshot"), key("key_screenshot")),
        tool("share", "Send link", () => run(win, "Browser:SendLink"), !isWeb)),
      group(m,
        row(m, "bookmark", "Bookmarks", () => m.go("bookmarks"), { more: true }),
        row(m, "history", "History", () => m.go("history"), { more: true }),
        tabGroups(m),
        row(m, "download", "Downloads", () => run(win, "Tools:Downloads"), { keys: key("key_openDownloads") }),
        row(m, "key", "Passwords", () => passwords.openManager(win)),
        row(m, "apps", "Add-ons and themes", () => run(win, "Tools:Addons"), { keys: key("key_openAddons") })),
      appearance(m),
      group(m,
        row(m, "settings", "Settings", () => win.openPreferences()),
        row(m, "toolbox", "More tools", () => m.go("tools"), { more: true }),
        row(m, "help", "Help and About", () => m.go("help"), { more: true })),
      row(m, "power", "Close DadsFam Browser", () => run(win, "cmd_quitApplication"), { keys: key("key_quitApplication") }),
    ];
  },

  async bookmarks(m) {
    const { win, doc } = m, key = id => shortcut(win, id), P = win.PlacesUtils;
    const bar = win.document.getElementById("PersonalToolbar"), shown = bar && !bar.collapsed;
    const recent = await safe("recent bookmarks", () => P.bookmarks.getRecent(12), []) || [];
    return [
      row(m, "bookmark-add", "Bookmark this page", () => run(win, "Browser:AddBookmarkAs"), { keys: key("addBookmarkAsKb"), off: !can(win, "Browser:AddBookmarkAs") }),
      row(m, "tabs", "Bookmark all open tabs", () => run(win, "Browser:BookmarkAllTabs"), { keys: key("bookmarkAllTabsKb"), off: !can(win, "Browser:BookmarkAllTabs") }),
      row(m, "search", "Search bookmarks", () => run(win, "Browser:SearchBookmarks")),
      row(m, "bookmark-bar", "Bookmarks bar", () => { win.BookmarkingUI.toggleBookmarksToolbar("app-menu"); m.again(); },
        { checked: shown, keys: key("viewBookmarksToolbarKb"), stay: true }),
      row(m, "sidebar", "Show beside the page", () => win.SidebarController.show("viewBookmarksSidebar"), { keys: key("viewBookmarksSidebarKb") }),
      row(m, "import", "Bring over from another browser", () => run(win, "cmd_file_importFromAnotherBrowser")),
      line(m), title(m, "Added last"),
      recent.length ? el(doc, "div.df-list", null, recent.map(b => link(m, b.url.href, b.title))) : el(doc, "p.df-empty", null, "You have no bookmarks yet."),
      line(m),
      row(m, "folder", "Manage bookmarks", () => run(win, "Browser:ShowAllBookmarks"), { keys: key("manBookmarkKb") }),
    ];
  },

  async history(m) {
    const { win, doc } = m, key = id => shortcut(win, id), S = win.SessionStore;
    const closedTabs = safe("closed tabs", () => S.getClosedTabData(win), []) || [];
    const closedWindows = safe("closed windows", () => S.getClosedWindowData(), []) || [];
    const seen = await safe("recent pages", () => recentPages(win), []) || [];
    return [
      row(m, "search", "Search history", () => run(win, "History:SearchHistory")),
      row(m, "sidebar", "Show beside the page", () => win.SidebarController.show("viewHistorySidebar"), { keys: key("key_gotoHistory") }),
      row(m, "undo", "Open the tabs from last time", () => run(win, "Browser:RestoreLastSession"), { off: !can(win, "Browser:RestoreLastSession") }),
      row(m, "broom", "Clear recent history", () => run(win, "Tools:Sanitize"), { keys: key("key_sanitize"), off: !can(win, "Tools:Sanitize") }),
      closedTabs.length || closedWindows.length ? [line(m), title(m, "Closed a moment ago"), el(doc, "div.df-list", null,
        closedWindows.slice(0, 3).map((w, i) => row(m, "window", w.title || "Window", () => win.undoCloseWindow(i),
          { sub: `Window with ${w.tabs.length} ${w.tabs.length == 1 ? "tab" : "tabs"}` })),
        closedTabs.slice(0, 6).map((t, i) => {
          const e = t.state?.entries?.[(t.state.index || t.state.entries.length) - 1];
          return row(m, e?.url ? pagePicture(m, e.url) : "tab", t.title || e?.title || e?.url || "Tab", () => win.undoCloseTab(win.gBrowser.selectedTab, i),
            { sub: site(e?.url) });
        }))] : null,
      line(m), title(m, "Pages you visited"),
      seen.length ? el(doc, "div.df-list", null, seen.map(p => link(m, p.url, p.title))) : el(doc, "p.df-empty", null, "Nothing here yet."),
      line(m),
      row(m, "history", "All history", () => run(win, "Browser:ShowAllHistory"), { keys: key("showAllHistoryKb") }),
    ];
  },

  tools(m) {
    const { win, doc } = m, key = id => shortcut(win, id);
    const bar = doc.getElementById("toolbar-menubar");
    const menuBar = bar && bar.getAttribute("autohide") != "true" && !bar.hasAttribute("autohide");
    const reader = doc.getElementById("View:ReaderView");
    return [
      row(m, "sliders", "Customise the buttons", () => run(win, "cmd_CustomizeToolbars"), { sub: "Drag buttons onto the side rail or the top bar" }),
      row(m, "sidebar", "Words on the side rail", () => { look.railSize = look.railSize == "labels" ? "icons" : "labels"; m.again(); },
        { checked: look.railSize == "labels", stay: true }),
      row(m, "menu", "Menu bar", () => { win.CustomizableUI.setToolbarVisibility("toolbar-menubar", !menuBar); m.again(); },
        { checked: menuBar, stay: true, sub: "File, Edit, View and so on. Or press Alt." }),
      line(m),
      row(m, "reader", "Reading view", () => run(win, "View:ReaderView"), { keys: key("key_toggleReaderMode"), off: !reader || reader.hidden || reader.getAttribute("disabled") == "true" }),
      row(m, "translate", "Translate this page", () => run(win, "cmd_translate"), { off: !can(win, "cmd_translate") }),
      row(m, "folder", "Open a file", () => run(win, "Browser:OpenFile"), { keys: key("openFileKb") }),
      row(m, "import", "Bring things over from another browser", () => run(win, "cmd_file_importFromAnotherBrowser")),
      row(m, "network-off", "Work offline", () => { run(win, "cmd_toggleOfflineStatus"); m.again(); }, { checked: Services.io.offline, stay: true }),
      line(m),
      row(m, "gauge", "Task manager", () => run(win, "View:AboutProcesses"), { keys: key("key_aboutProcesses") }),
      row(m, "info", "Page details", () => run(win, "View:PageInfo"), { keys: key("key_viewInfo"), off: !can(win, "View:PageInfo") }),
      row(m, "code", "Page source", () => run(win, "View:PageSource"), { keys: key("key_viewSource"), off: !can(win, "View:PageSource") }),
      webTools(m),
    ];
  },

  help(m) {
    const { win, doc } = m;
    safe("help menu", () => win.buildHelpMenu());
    const known = { helpSafeMode: ["flask", "Troubleshoot mode"], troubleShooting: ["toolbox", "Troubleshooting information"],
      aboutName: ["info", "About DadsFam Browser"] };
    // Mozilla's help site (our help page links to it), and reports that would go to Mozilla or to Google.
    const skip = new Set(["menu_openHelp", "help_reportBrokenSite", "menu_HelpPopup_reportPhishingtoolmenu", "menu_HelpPopup_reportPhishingErrortoolmenu",
      "feedbackPage", "menu_referralsPage", "helpSwitchDevice", "menu_openTour", "menu_keyboardShortcuts"]);
    const items = [...doc.querySelectorAll("#menu_HelpPopup > menuitem")].filter(i => !i.hidden && !skip.has(i.id));
    const make = i => {
      const [name, text] = known[i.id] || ["help", i.getAttribute("label") || i.id];
      return row(m, name, i.id == "helpSafeMode" ? i.getAttribute("label") || text : text, () => i.doCommand(), { off: i.getAttribute("disabled") == "true" });
    };
    const about = items.find(i => i.id == "aboutName");
    return [
      row(m, "help", "Help", () => win.openTrustedLinkIn("resource://dadsfam/help.html", "tab")),
      row(m, "heart", "What this browser does for you", () => win.openTrustedLinkIn("resource://dadsfam/welcome.html", "tab")),
      row(m, "keyboard", "Keyboard shortcuts", () => win.openTrustedLinkIn("about:keyboard", "tab")),
      row(m, "globe", "DadsFam website", () => win.openTrustedLinkIn("https://www.dadsfam.co.za/", "tab")),
      line(m),
      ...items.filter(i => i != about).map(make),
      line(m),
      about ? make(about) : row(m, "info", "About DadsFam Browser", () => win.openAboutDialog()),
    ];
  },
};

const names = { bookmarks: "Bookmarks", history: "History", tools: "More tools", help: "Help and About", webtools: "For web developers", groups: "Tab groups" };

/* ---- parts of the main page ---- */

/** Anything the engine wants to tell people in its own menu: an add-on waiting for a yes or no, an update. */
function notices(m) {
  const { win, doc } = m, out = [];
  for (const b of win.PanelUI.addonNotificationContainer?.children || []) {
    out.push(row(m, "apps-warn", b.getAttribute("label"), () => b.doCommand()));
  }
  const u = updater.state;
  if (updates.state.ready || u.phase == "restart") out.push(row(m, "sync", "Restart to finish the update", () => updates.restart(), { sub: "Your tabs come back" }));
  else if (u.phase == "found") {
    const v = u.release?.version || pref.str("dadsfam.update.available");
    out.push(row(m, "download", v ? `DadsFam Browser ${v} is ready` : "A DadsFam Browser update is ready", () => win.openPreferences("paneAbout"),
      { sub: "See it in Settings" }));
  }
  const banner = win.PanelUI.mainView?.querySelector("#appMenu-update-banner");
  if (banner && !banner.hidden) out.push(row(m, "download", banner.getAttribute("label") || "An update is ready", () => banner.doCommand()));
  return out.length ? el(doc, "div.df-notices", { role: "status" }, out) : null;
}

function account(m) {
  const { win, doc } = m;
  if (!pref.bool("identity.fxaccounts.enabled", true) || win.PrivateBrowsingUtils.isWindowPrivate(win)) return null;
  const S = safe("account", () => ChromeUtils.importESModule("resource://services-sync/UIState.sys.mjs").UIState.get(), null);
  const signedIn = S?.status == "signed_in", trouble = S?.status == "login_failed" || S?.status == "not_verified";
  // Sync is there for people who want it (Settings, and the help page explains it), but the menu doesn't ask anybody to sign in.
  if (!signedIn && !trouble) return null;
  const who = S?.displayName || S?.email || "";
  const open = () => win.gSync.openPrefs("menupanel");
  return el(doc, "div.df-account", null,
    el(doc, "button.df-account-main", { type: "button", onclick: () => m.pick(open) },
      el(doc, "span.df-face", null, S?.avatarURL && !S.avatarIsDefault ? el(doc, "img", { src: S.avatarURL, alt: "" }) : icon(doc, "person")),
      el(doc, "span.df-item-words", null,
        el(doc, "span.df-item-text", null, signedIn ? who : "Please sign in to sync again"),
        el(doc, "span.df-item-sub", null, signedIn ? (S.syncEnabled ? S.syncing ? "Syncing now…" : "Signed in and syncing" : "Signed in. Syncing is off.") : who))),
    signedIn && S.syncEnabled ? el(doc, "button.df-round", { type: "button", title: "Sync now", "aria-label": "Sync now", onclick: () => m.pick(() => win.gSync.doSync()) }, icon(doc, "sync")) : null);
}

function zoom(m) {
  const { win, doc } = m;
  const word = el(doc, "button.df-zoom-now", { type: "button", title: "Back to normal size" });
  const show = () => {
    const z = safe("zoom", () => Math.round(win.ZoomManager.zoom * 100), 100);
    word.textContent = z + "%";
  };
  const step = id => () => { run(win, id); m.win.setTimeout(show, 60); };
  word.addEventListener("click", step("cmd_fullZoomReset"));
  show();
  const full = win.fullScreen;
  return el(doc, "div.df-zoom", null, icon(doc, "zoom-in"), el(doc, "span.df-item-text", null, "Page size"),
    el(doc, "div.df-zoom-set", { role: "group", "aria-label": "Page size" },
      el(doc, "button.df-round", { type: "button", "aria-label": "Smaller", title: `Smaller (${shortcut(win, "key_fullZoomReduce")})`, onclick: step("cmd_fullZoomReduce") }, icon(doc, "minus")),
      word,
      el(doc, "button.df-round", { type: "button", "aria-label": "Bigger", title: `Bigger (${shortcut(win, "key_fullZoomEnlarge")})`, onclick: step("cmd_fullZoomEnlarge") }, icon(doc, "plus"))),
    el(doc, "button.df-round.df-full", { type: "button", "aria-label": full ? "Leave full screen" : "Full screen", "aria-pressed": String(full),
      title: `${full ? "Leave full screen" : "Full screen"} (${shortcut(win, "key_enterFullScreen")})`, onclick: () => m.pick(() => win.BrowserCommands.fullScreen()) },
    icon(doc, full ? "shrink" : "expand")));
}

function appearance(m) {
  const { doc } = m, now = look.mode;
  const choice = (id, name, text) => el(doc, "button.df-choice", { type: "button", role: "radio", "aria-checked": String(now == id),
    tabindex: now == id || (!now && id == "auto") ? "0" : "-1", "data-mode": id, onclick: () => {
      safe("appearance", async () => { await look.setMode(id); });
      for (const c of box.children) {
        const on = c.dataset.mode == id;
        c.setAttribute("aria-checked", String(on));
        c.tabIndex = on ? 0 : -1;
      }
    } }, icon(doc, name), el(doc, "span", null, text));
  const box = el(doc, "div.df-choices", { role: "radiogroup", "aria-label": "Colours", onkeydown: ev => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
    if (!step) return;
    const all = [...box.children], next = all[(all.indexOf(ev.target) + step + all.length) % all.length];
    next.focus();
    next.click();
    ev.preventDefault();
    ev.stopPropagation();
  } }, choice("light", "sun", "Light"), choice("dark", "moon", "Dark"), choice("auto", "auto-theme", "Automatic"));
  return box;
}

function link(m, url, text) {
  const go = ev => {
    const where = m.win.BrowserUtils.whereToOpenLink(ev, false, true);
    m.win.openTrustedLinkIn(url, where == "current" && !/^(about:(blank|newtab|home|privatebrowsing)|resource:\/\/dadsfam\/)/.test(m.win.gBrowser.currentURI.spec) ? "tab" : where,
      { allowInheritPrincipal: false });
    m.close();
  };
  const b = el(m.doc, "button.df-item", { type: "button", title: url, onclick: go, onauxclick: ev => { if (ev.button == 1) go(ev); } },
    pagePicture(m, url), el(m.doc, "span.df-item-words", null, el(m.doc, "span.df-item-text", null, text || url), el(m.doc, "span.df-item-sub", null, site(url))));
  return b;
}

async function recentPages(win) {
  const P = win.PlacesUtils, q = P.history.getNewQuery(), o = P.history.getNewQueryOptions();
  o.maxResults = 12;
  o.sortingMode = o.SORT_BY_DATE_DESCENDING;
  o.includeHidden = false;
  const root = P.history.executeQuery(q, o).root, out = [];
  root.containerOpen = true;
  for (let i = 0; i < root.childCount; i++) out.push({ url: root.getChild(i).uri, title: root.getChild(i).title });
  root.containerOpen = false;
  return out;
}

/** The engine's developer menu, as it is in this version. */
function webTools(m) {
  const pop = m.doc.getElementById("menuWebDeveloperPopup") || m.doc.querySelector("#browserToolsMenu > menupopup");
  return pop ? row(m, "code", "For web developers", () => m.go("webtools"), { more: true }) : null;
}
pages.webtools = m => {
  const pop = m.doc.getElementById("menuWebDeveloperPopup") || m.doc.querySelector("#browserToolsMenu > menupopup");
  const skip = new Set(["menu_taskManager", "menu_pageSource", "menu_pageInfo"]);
  const show = [...(pop?.children || [])].filter(i => !i.hidden && !skip.has(i.id));
  return show.map(i => i.localName == "menuseparator" ? line(m)
    : row(m, "toolbox", i.getAttribute("label") || i.id, () => i.doCommand(), { off: i.getAttribute("disabled") == "true",
      keys: i.getAttribute("acceltext") || shortcut(m.win, i.getAttribute("key")) }))
    .filter((n, i, all) => !(n.className == "df-line" && (i == 0 || i == all.length - 1 || all[i - 1].className == "df-line")));
};

/** Saved tab groups, when there are any. */
function tabGroups(m) {
  const open = safe("groups", () => m.win.gBrowser.getAllTabGroups?.() || [], []);
  const saved = safe("saved groups", () => m.win.SessionStore.getSavedTabGroups?.() || [], []);
  return open.length || saved.length ? row(m, "tab-groups", "Tab groups", () => m.go("groups"), { more: true }) : null;
}
pages.groups = m => {
  const { win } = m;
  const open = safe("groups", () => win.gBrowser.getAllTabGroups?.() || [], []), saved = safe("saved groups", () => win.SessionStore.getSavedTabGroups?.() || [], []);
  const dot = colour => el(m.doc, "span.df-dot", { style: `background: var(--tab-group-color-${/^[a-z]+$/.test(colour) ? colour : "blue"}, #3d8bfd)` });
  const count = t => `${t} ${t == 1 ? "tab" : "tabs"}`;
  return [
    open.length ? [title(m, "Open"), ...open.map(g => row(m, dot(g.color), g.label || "Group without a name", () => g.select ? g.select() : win.gBrowser.selectedTab = g.tabs[0], { sub: count(g.tabs.length) }))] : null,
    saved.length ? [title(m, "Saved"), ...saved.map(g => row(m, dot(g.color), g.name || "Group without a name", () => win.SessionStore.openSavedTabGroup(g.id, win), { sub: count(g.tabs?.length || 0) }))] : null,
  ].flat().filter(Boolean);
};

/* ---- the panel itself ---- */

class Menu {
  constructor(win) {
    this.win = win;
    this.doc = win.document;
    this.button = win.PanelUI.menuButton;
    this.panel = panel(win, ID, "Main menu");
    this.body = this.panel.querySelector(".df-panel-body");
    this.page = "main";
    this.panel.addEventListener("popuphidden", ev => {
      if (ev.target != this.panel) return;
      this.button.removeAttribute("open");
      this.button.setAttribute("aria-expanded", "false");
      this.body.replaceChildren();
      this.page = "main";
    });
    this.panel.addEventListener("popupshown", ev => {
      if (ev.target != this.panel) return;
      this.button.setAttribute("open", "true");
      this.button.setAttribute("aria-expanded", "true");
    });
    this.panel.addEventListener("keydown", ev => {
      if ((ev.key == "ArrowLeft" || ev.key == "Backspace") && this.page != "main" && ev.target.role != "radio") {
        ev.preventDefault();
        this.go(this.parent(), true);
      } else if (ev.key == "ArrowRight" && ev.target.getAttribute?.("aria-haspopup")) {
        ev.preventDefault();
        ev.target.click();
      }
    });
  }

  parent() { return this.page == "webtools" ? "tools" : "main"; }

  async fill(page) {
    const list = (await pages[page](this)).flat(2).filter(Boolean);
    const head = page == "main" ? null : el(this.doc, "div.df-head", null,
      el(this.doc, "button.df-round", { type: "button", "aria-label": "Back", title: "Back", onclick: () => this.go(this.parent(), true) }, icon(this.doc, "back")),
      el(this.doc, "h2", null, names[page] || ""));
    const from = this.page;
    this.page = page;
    const view = el(this.doc, "div.df-page", { "data-page": page }, list);
    this.body.replaceChildren(...[head, view].filter(Boolean));
    this.body.scrollTop = 0;
    return from;
  }

  async go(page, back) {
    try {
      const from = await this.fill(page);
      const buttons = [...this.body.querySelectorAll(".df-page button:not([disabled])")];
      const at = back ? buttons.find(b => b.textContent == names[from]) : buttons[0];
      (at || buttons[0])?.focus({ focusVisible: false });
    } catch (e) {
      note(`menu page ${page}`, e);
      this.stock();
    }
  }

  /** Draw the same page again after a switch was flipped, and keep the keyboard where it was. */
  async again() {
    const all = () => [...this.body.querySelectorAll("button")];
    const at = all().indexOf(this.doc.activeElement);
    await this.win.promiseDocumentFlushed?.(() => {});
    if (this.panel.state != "open") return;
    await this.fill(this.page);
    all()[at]?.focus({ focusVisible: false });
  }

  pick(act, stay) {
    if (!stay) this.close();
    // Let the panel go first, so a dialog or another panel can have the focus.
    if (stay) safe("menu item", act);
    else this.win.setTimeout(() => safe("menu item", act), 0);
  }

  close() { if (this.panel.state == "open" || this.panel.state == "showing") this.panel.hidePopup(); }

  async open(keyboard) {
    await this.fill("main");
    openBeside(this.win, this.panel, this.button, keyboard ? "keys" : "mouse");
  }

  stock() {
    this.close();
    this.win.setTimeout(() => stock.get(this.win)?.show.call(this.win.PanelUI), 0);
  }
}

const stock = new WeakMap();

export const menu = {
  ready(win) {
    const P = win.PanelUI;
    if (!P || stock.has(win)) return;
    if (pref.bool("dadsfam.menu.stock")) return;
    stock.set(win, { toggle: P.toggle, show: P.show });
    const mine = new Menu(win);
    P.menuButton.setAttribute("aria-haspopup", "dialog");
    P.menuButton.setAttribute("aria-expanded", "false");
    const tip = "Menu: everything the browser can do";
    for (const name of ["data-l10n-id", "data-l10n-args"]) P.menuButton.removeAttribute(name);
    P.menuButton.setAttribute("tooltiptext", tip);
    P.menuButton.setAttribute("aria-label", "Main menu");
    P.menuButton.setAttribute("label", "Menu");
    P.toggle = ev => {
      if (win.document.documentElement.hasAttribute("customizing")) return;
      if (mine.panel.state == "open") { mine.close(); return; }
      if (P.panel?.state == "open") { P.hide(); return; }
      if (mine.panel.state != "closed") return;
      mine.open(ev?.type == "keypress").catch(e => {
        note("menu", e);
        stock.get(win).show.call(P, ev);
      });
    };
    win.DadsFamMenu = mine;                    // for the tests
  },
};
