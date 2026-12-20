/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* What is different on Windows. The engine knows itself as firefox.exe there; people have "DadsFam Browser.exe", which
 * finds the right engine and the right profile. So everything that Windows should remember about this browser (main
 * browser, pinned icons) has to go through our own program. */

import { safe } from "resource://dadsfam/ui/util.sys.mjs";

const WINDOWS = Services.appinfo.OS == "WINNT";
const CHOSEN = "Software\\Microsoft\\Windows\\Shell\\Associations\\UrlAssociations\\https\\";
const FILES = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\";
let icon = null, done = false;

/** "DadsFam Browser.exe", two folders above the engine. null when this engine wasn't put there by our updater. */
export function launcher() {
  if (!WINDOWS) return null;
  const engines = Services.dirsvc.get("GreD", Ci.nsIFile).parent;
  if (engines?.leafName != "engines") return null;
  const file = engines.parent;
  file.append("DadsFam Browser.exe");
  return file.exists() ? file : null;
}

export function ask(...args) {
  const file = launcher();
  if (!file) return false;
  const p = Cc["@mozilla.org/process/util;1"].createInstance(Ci.nsIProcess);
  p.init(file);
  p.runwAsync(args, args.length);
  return true;
}

function read(path, name) {
  const key = Cc["@mozilla.org/windows-registry-key;1"].createInstance(Ci.nsIWindowsRegKey);
  try {
    key.open(Ci.nsIWindowsRegKey.ROOT_KEY_CURRENT_USER, path, Ci.nsIWindowsRegKey.ACCESS_READ);
    return key.readStringValue(name);
  } catch (e) {
    return "";
  } finally {
    try { key.close(); } catch (e) {}
  }
}
const mainBrowser = () => (read(CHOSEN + "UserChoiceLatest\\ProgId", "ProgId") || read(CHOSEN + "UserChoice", "ProgId")) == "DadsFamBrowserURL";
const opens = type => read(FILES + type + "\\UserChoice", "ProgId") == "DadsFamBrowserHTML";

function choose() {
  if (ask("--make-default")) return;
  const { ShellService } = ChromeUtils.importESModule("moz-src:///browser/components/shell/ShellService.sys.mjs");
  ShellService.shellService.launchModernSettingsDialogDefaultApps();
}

/** Settings, the welcome page and the engine itself all ask this one service. */
function ourAnswers() {
  const { ShellService } = ChromeUtils.importESModule("moz-src:///browser/components/shell/ShellService.sys.mjs");
  const ours = {
    isDefaultBrowser: () => mainBrowser(),
    isDefaultBrowserAsync: async () => mainBrowser(),
    isDefaultHandlerFor: what => what.startsWith(".") ? opens(what) : mainBrowser(),
    setAsDefault: async () => choose(),
    setDefaultBrowser: async () => choose(),
    setAsDefaultUserChoice: async () => choose(),
    setAsDefaultPDFHandler: async () => choose(),
    isOneClickSetDefaultEnabled: () => false,
    doesAppNeedPin: async () => false,
    doesAppNeedStartMenuPin: async () => false,
    pinToTaskbar: async () => false,
    pinToStartMenu: async () => false,
  };
  for (const [name, fn] of Object.entries(ours)) if (name in ShellService) ShellService[name] = fn;
}

/** Dialogs and other windows would show the engine's own icon in their title bar. */
async function dress(win) {
  if (!icon) {
    /* not with the window's own fetch: many of these windows may not load anything that isn't theirs */
    const { NetUtil } = ChromeUtils.importESModule("resource://gre/modules/NetUtil.sys.mjs");
    const data = await new Promise((yes, no) => NetUtil.asyncFetch({ uri: "chrome://branding/content/icon64.png", loadUsingSystemPrincipal: true },
      (stream, result) => Components.isSuccessCode(result) ? yes(NetUtil.readInputStream(stream, stream.available())) : no(new Error("no picture"))));
    icon = Cc["@mozilla.org/image/tools;1"].getService(Ci.imgITools).decodeImageFromArrayBuffer(data, "image/png");
  }
  Cc["@mozilla.org/windows-ui-utils;1"].getService(Ci.nsIWindowsUIUtils).setWindowIcon(win, icon, icon);
}

export const windows = {
  ready() {
    if (!WINDOWS || done) return;
    done = true;
    safe("main browser", ourAnswers);
  },
  /** Every window of the browser that isn't the main one. */
  other(win) {
    if (!WINDOWS || win.top != win || win.location.href.startsWith("chrome://browser/content/browser.xhtml")) return;
    win.addEventListener("load", () => dress(win).catch(e => Services.console.logStringMessage("DadsFam window icon: " + e)), { once: true });
  },
};
