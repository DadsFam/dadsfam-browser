/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* The page's side of the line between our start page and the browser. It passes questions on and answers back, as plain
 * text. What may be asked is decided in DadsFamParent.sys.mjs. */

export class DadsFamChild extends JSWindowActorChild {
  async handleEvent(event) {
    const doc = this.document;
    if (event.type == "DOMDocElementInserted") {
      // Before anything is drawn, so that a private window never flashes the ordinary page.
      const { PrivateBrowsingUtils } = ChromeUtils.importESModule("resource://gre/modules/PrivateBrowsingUtils.sys.mjs");
      const root = doc?.documentElement;
      if (root && PrivateBrowsingUtils.isContentWindowPrivate(this.contentWindow)) root.setAttribute("private", "");
      root?.setAttribute("helper", "");
      return;
    }
    if (event.type != "DadsFam:Ask" || typeof event.detail != "string" || event.detail.length > 60000) return;
    let question, answer;
    try { question = JSON.parse(event.detail); } catch (e) { return; }
    try {
      answer = { ok: true, value: await this.sendQuery("Ask", { what: String(question.what), with: question.with ?? null }) };
    } catch (e) {
      answer = { ok: false, error: String(e?.message || e) };
    }
    const win = this.contentWindow;
    if (!win || this.document != doc) return;
    doc.dispatchEvent(new win.CustomEvent("DadsFam:Answer", { detail: JSON.stringify({ id: Number(question.id), ...answer }) }));
  }

  receiveMessage(message) {
    const win = this.contentWindow;
    if (message.name == "Changed" && win) this.document.dispatchEvent(new win.CustomEvent("DadsFam:Changed"));
  }
}
