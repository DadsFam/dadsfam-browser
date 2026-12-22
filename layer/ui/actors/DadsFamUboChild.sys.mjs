/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Runs inside uBlock Origin's own background page, and only there (see blocked.sys.mjs). It reads or replaces uBlock's
 * list of trusted sites the same way uBlock's own settings page does, so that Shield's "Turn off for this site" and
 * uBlock's big power button are one and the same switch. Nothing else is asked of uBlock. */

const { setTimeout, clearTimeout } = ChromeUtils.importESModule("resource://gre/modules/Timer.sys.mjs");

export class DadsFamUboChild extends JSWindowActorChild {
  async receiveMessage(message) {
    if (message.name != "Trusted") return null;
    const win = this.contentWindow, page = win?.wrappedJSObject;
    const handler = page?.vAPI?.messaging?.defaultHandler;
    if (typeof handler != "function") throw new Error("uBlock Origin looks different now");
    const lines = message.data?.lines;
    if (lines != null) {
      if (!Array.isArray(lines) || lines.length > 5000 || lines.some(l => typeof l != "string" || l.length > 500)) throw new Error("not a list of sites");
      await ask(win, handler, { what: "setWhitelist", whitelist: lines.join("\n") });
    }
    const answer = await ask(win, handler, { what: "getWhitelist" });
    if (!Array.isArray(answer?.whitelist)) throw new Error("uBlock Origin didn't answer");
    return answer.whitelist.filter(l => typeof l == "string");
  }
}

/* One question to uBlock's own message handler; what comes back is a plain copy of its answer. Up to uBlock 1.77 the
 * handler answers through the callback it is given; from 1.78 on it is an async function whose promise carries the
 * answer. Both are taken, whichever comes first. */
function ask(win, handler, request) {
  return new Promise((resolve, reject) => {
    let done = false, timer = null;
    const end = (fn, value) => { if (!done) { done = true; clearTimeout(timer); fn(value); } };
    const answer = r => { try { end(resolve, r === undefined ? null : JSON.parse(JSON.stringify(r))); } catch (e) { end(reject, e); } };
    timer = setTimeout(() => end(reject, new Error("uBlock Origin didn't answer")), 10000);
    try {
      const back = handler(Cu.cloneInto(request, win), Cu.cloneInto({ privileged: true }, win), Cu.exportFunction(answer, win));
      if (typeof back?.then == "function") {
        back.then(Cu.exportFunction(answer, win), Cu.exportFunction(e => end(reject, new Error(`uBlock Origin: ${e}`)), win));
      }
    } catch (e) {
      end(reject, e);
    }
  });
}
