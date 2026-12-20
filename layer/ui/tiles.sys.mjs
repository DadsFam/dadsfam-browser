/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The tiles on the start page: which sites, in which order, and their pictures. */

import { pref, safe } from "resource://dadsfam/ui/util.sys.mjs";

const PREF = "dadsfam.start.tiles";
const MOST = 24;
const FIRST = [
  ["Gmail", "https://mail.google.com/"], ["Outlook", "https://outlook.live.com/"], ["YouTube", "https://www.youtube.com/"],
  ["WhatsApp", "https://web.whatsapp.com/"], ["DadsFam", "https://www.dadsfam.co.za/"], ["AdsOff", "https://adsoff.co.za/"],
  ["Plugins", "https://plugins.dadsfam.co.za/"], ["Facebook", "https://www.facebook.com/"],
].map(([title, url]) => ({ title, url }));

/** Only a name and an ordinary web address, never anything else that a page might send along. */
function clean(list) {
  if (!Array.isArray(list)) throw new Error("no such list");
  const out = [];
  for (const t of list.slice(0, MOST)) {
    let uri;
    try { uri = Services.io.newURI(String(t?.url).slice(0, 2000)); } catch (e) { continue; }
    if (!uri.schemeIs("https") && !uri.schemeIs("http")) continue;
    const title = String(t.title ?? "").replace(/[\u0000-\u001f\u007f‪-‮⁦-⁩]/g, "").trim().slice(0, 40);
    out.push({ title: title || uri.host.replace(/^www\./, ""), url: uri.spec });
  }
  return out;
}

function saved() {
  const text = pref.str(PREF);
  if (!text) return FIRST;
  return safe("tiles", () => clean(JSON.parse(text)), FIRST) || FIRST;
}

/** The site's own picture, if the browser has seen it before. Nothing is fetched for this. */
async function picture(url) {
  try {
    const { PlacesUtils } = ChromeUtils.importESModule("resource://gre/modules/PlacesUtils.sys.mjs");
    const icon = await PlacesUtils.favicons.getFaviconForPage(Services.io.newURI(url), 64);
    const data = icon?.dataURI?.spec || "";
    return data.startsWith("data:image/") && data.length < 200000 ? data : "";
  } catch (e) {
    return "";
  }
}

export const tiles = {
  async list() {
    return Promise.all(saved().map(async t => ({ ...t, picture: await picture(t.url) })));
  },
  save(list) {
    Services.prefs.setStringPref(PREF, JSON.stringify(clean(list)));
    return this.list();
  },
  reset() {
    Services.prefs.clearUserPref(PREF);
    return this.list();
  },
};
