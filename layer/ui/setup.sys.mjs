/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Things that happen once per profile: laying out the toolbars, for new people and for people coming from 1.x, and the
 * small exceptions some sign-in pages need. Each has its own marker, so a choice made later is never undone. */

import { eachBrowserWindow, pref, safe } from "resource://dadsfam/ui/util.sys.mjs";
import { rail } from "resource://dadsfam/ui/rail.sys.mjs";

const LAYOUT = "dadsfam.layout";
const LAYOUT_NOW = 2;

/** The rail holds these now, so the top bar doesn't need them a second time. */
function arrange(CUI) {
  CUI.beginBatchUpdate();
  try {
    rail.DEFAULTS.forEach((id, i) => {
      if (id == "spring") return;
      const at = CUI.getPlacementOfWidget(id);
      if (at?.area != rail.ID) CUI.addWidgetToArea(id, rail.ID, i);
    });
    // The spring keeps Settings at the bottom.
    const order = CUI.getWidgetIdsInArea(rail.ID);
    if (!order.some(id => id.includes("spring"))) {
      const last = order.indexOf("preferences-button");
      CUI.addWidgetToArea("spring", rail.ID, last < 0 ? undefined : last);
    }
    for (const id of CUI.getWidgetIdsInArea(CUI.AREA_NAVBAR)) {
      if (id == "sidebar-button" || id == "firefox-view-button" || /^(customizableui-special-)?(spring|spacer)\d*$/.test(id)) {
        CUI.removeWidgetFromArea(id);
      }
    }
  } finally {
    CUI.endBatchUpdate();
  }
}

/* Some sign-in pages use an invisible "are you human" check that fails without a word when tracking protection is at its
 * strictest. This is the same as switching protection off for these sites in the address bar. uBlock and Shield still
 * protect them. */
function signInExceptions() {
  if (pref.bool("dadsfam.signin-exceptions.v2")) return;
  for (const site of ["https://claude.ai", "https://www.anthropic.com", "https://claude.com", "https://www.claude.com"]) {
    const who = Services.scriptSecurityManager.createContentPrincipalFromOrigin(site);
    Services.perms.addFromPrincipal(who, "trackingprotection", Services.perms.ALLOW_ACTION);
  }
  Services.prefs.setBoolPref("dadsfam.signin-exceptions.v2", true);
}

let listening = false;

export const setup = {
  arrange,

  ready(win) {
    const CUI = win.CustomizableUI;
    if (pref.int(LAYOUT) < LAYOUT_NOW) {
      safe("layout", () => arrange(CUI));
      Services.prefs.setIntPref(LAYOUT, LAYOUT_NOW);
    }
    if (!listening) {
      listening = true;
      // "Restore defaults" in Customise toolbar means our defaults, not the bare engine's.
      let waiting = false;
      CUI.addListener({
        onAreaReset() {
          if (waiting) return;
          waiting = true;
          win.setTimeout(() => { waiting = false; safe("layout after a reset", () => arrange(CUI)); }, 0);
        },
      });
      safe("sign-in exceptions", signInExceptions);
    }
  },

  refresh() { eachBrowserWindow(win => arrange(win.CustomizableUI)); },
};
