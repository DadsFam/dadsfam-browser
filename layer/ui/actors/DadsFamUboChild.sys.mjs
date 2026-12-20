/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Runs inside uBlock Origin's own background page, and only there (see blocked.sys.mjs). It reads or replaces uBlock's
 * list of trusted sites the same way uBlock's own settings page does, so that Shield's "Turn off for this site" and
 * uBlock's big power button are one and the same switch. Nothing else is asked of uBlock. */

export class DadsFamUboChild extends JSWindowActorChild {
  receiveMessage(message) {
    if (message.name != "Trusted") return null;
    const win = this.contentWindow, page = win?.wrappedJSObject;
    const handler = page?.vAPI?.messaging?.defaultHandler;
    if (typeof handler != "function") throw new Error("uBlock Origin looks different now");
    const lines = message.data?.lines;
    if (lines != null) {
      if (!Array.isArray(lines) || lines.length > 5000 || lines.some(l => typeof l != "string" || l.length > 500)) throw new Error("not a list of sites");
      handler(Cu.cloneInto({ what: "setWhitelist", whitelist: lines.join("\n") }, win), Cu.cloneInto({ privileged: true }, win),
        Cu.exportFunction(() => {}, win));
    }
    let answer = null;
    handler(Cu.cloneInto({ what: "getWhitelist" }, win), Cu.cloneInto({ privileged: true }, win),
      Cu.exportFunction(r => { answer = JSON.parse(JSON.stringify(r?.whitelist ?? null)); }, win));
    if (!Array.isArray(answer)) throw new Error("uBlock Origin didn't answer");
    return answer.filter(l => typeof l == "string");
  }
}
