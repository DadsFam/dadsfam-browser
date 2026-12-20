/* This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
 * distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/. */

/* Asks the browser something and waits for the answer: ask("state").then(...). The other side is
 * ui/actors/DadsFamParent.sys.mjs, which decides what may be asked. Without it every question fails, and the page keeps
 * working as an ordinary page. */
"use strict";
const ask = (() => {
  const waiting = new Map();
  let next = 1;
  document.addEventListener("DadsFam:Answer", ev => {
    const answer = JSON.parse(ev.detail), w = waiting.get(answer.id);
    if (!w) return;
    waiting.delete(answer.id);
    answer.ok ? w.done(answer.value) : w.fail(new Error(answer.error));
  });
  return (what, value = null) => new Promise((done, fail) => {
    if (!document.documentElement.hasAttribute("helper")) { fail(new Error("no helper")); return; }
    const id = next++;
    waiting.set(id, { done, fail });
    document.dispatchEvent(new CustomEvent("DadsFam:Ask", { detail: JSON.stringify({ id, what, with: value }) }));
    setTimeout(() => { if (waiting.delete(id)) fail(new Error("no answer")); }, 15000);
  });
})();
